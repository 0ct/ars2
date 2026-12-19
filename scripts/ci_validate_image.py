#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath


IMAGE_NAME = "istoreos-armsr-armv8-ars2-squashfs-sysupgrade.img"
GENERIC_OUTPUTS = (
    "istoreos-armsr-armv8-generic-initramfs-kernel.bin",
    "istoreos-armsr-armv8-generic-squashfs-combined-efi.img.gz",
    "istoreos-armsr-armv8-ars2-rootfs.cpio.gz",
    "istoreos-armsr-armv8-ars2-targz-rootfs.tar.gz",
)
REQUIRED_ROOTFS_FILES = (
    "/usr/bin/dockerd",
    "/usr/bin/containerd",
    "/usr/bin/ctr",
    "/usr/sbin/runc",
    "/usr/bin/containerd-shim-runc-v2",
    "/usr/libexec/sftp-server",
)
PROXY_ROOTFS_FILES = (
    "/usr/sbin/ars2-openclash-install",
    "/usr/share/ars2/openclash-runtime.lock",
    "/usr/lib/lua/luci/controller/admin/xfrpc.lua",
    "/usr/lib/lua/luci/model/cbi/xfrpc.lua",
)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def context_files(context):
    return sorted(
        path
        for path in context.rglob("*")
        if path.is_file() and path != context / "manifest.json"
    )


def write_context_manifest(context):
    files = {
        path.relative_to(context).as_posix(): sha256(path)
        for path in context_files(context)
    }
    (context / "manifest.json").write_text(
        json.dumps({"schema": 1, "files": files}, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


def verify_context(context):
    manifest_path = context / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != 1 or not isinstance(manifest.get("files"), dict):
        raise SystemExit("invalid validation context manifest")
    expected = manifest["files"]
    for name, wanted in expected.items():
        pure = PurePosixPath(name)
        if pure.is_absolute() or ".." in pure.parts or not re.fullmatch(r"[0-9a-f]{64}", wanted):
            raise SystemExit(f"unsafe validation context entry: {name!r}")
        path = context / pure
        if not path.is_file() or sha256(path) != wanted:
            raise SystemExit(f"validation context hash mismatch: {name}")
    actual = {path.relative_to(context).as_posix() for path in context_files(context)}
    if actual != set(expected):
        raise SystemExit("validation context contains missing or unexpected files")


def copy_dependency(source, library_directory):
    destination = library_directory / source.name
    if destination.exists() and sha256(destination) != sha256(source):
        raise SystemExit(f"conflicting validation tool dependency: {source.name}")
    shutil.copy2(source, destination)


def collect_dependencies(binary, library_directory):
    result = subprocess.run(["ldd", str(binary)], text=True, capture_output=True)
    output = result.stdout + result.stderr
    if result.returncode != 0:
        if "not a dynamic executable" in output:
            return
        raise SystemExit(f"ldd failed for {binary}: {output.strip()}")
    for line in output.splitlines():
        if "not found" in line:
            raise SystemExit(f"missing validation tool dependency: {line.strip()}")
        match = re.search(r"=>\s+(/[^\s]+)", line) or re.match(r"\s*(/[^\s]+)", line)
        if not match:
            continue
        source = Path(match[1])
        if source.as_posix().startswith(("/lib/", "/usr/lib/", "/lib64/", "/usr/lib64/")):
            continue
        if not source.is_file():
            raise SystemExit(f"unreadable validation tool dependency: {source}")
        copy_dependency(source, library_directory)


def pack_context(root, output):
    build = root / ".build/istoreos"
    target = build / "bin/targets/armsr/armv8"
    output.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target / IMAGE_NAME, output / "ars2-sysupgrade.img")
    context = output / "ars2-validation-context"
    if context.exists():
        shutil.rmtree(context)
    binary_directory = context / "bin"
    library_directory = context / "lib"
    binary_directory.mkdir(parents=True)
    library_directory.mkdir()
    for name in ("fwtool", "ucert", "usign"):
        binary = build / "staging_dir/host/bin" / name
        destination = binary_directory / name
        shutil.copy2(binary, destination)
        collect_dependencies(binary, library_directory)
    quickstart = build / "feeds/nas_luci/luci/luci-app-quickstart"
    if not (quickstart / "tests/security_regression.lua").is_file():
        raise SystemExit("QuickStart validation source is missing")
    shutil.copytree(quickstart, context / "quickstart")
    shutil.copy2(build / "key-build.pub", context / "key-build.pub")
    kernels = list((target / "packages").glob("kernel-*.apk"))
    if len(kernels) != 1:
        raise SystemExit(f"expected exactly one kernel APK, found {len(kernels)}")
    kernel_directory = context / "kernel"
    kernel_directory.mkdir()
    shutil.copy2(kernels[0], kernel_directory / kernels[0].name)
    write_context_manifest(context)


def run_checked(arguments, **kwargs):
    print("+", " ".join(str(argument) for argument in arguments), flush=True)
    return subprocess.run([str(argument) for argument in arguments], check=True, **kwargs)


def rootfs_paths(listing):
    paths = set()
    for line in listing.splitlines():
        path = line.strip()
        if path == "squashfs-root":
            path = "/"
        elif path.startswith("squashfs-root/"):
            path = path[len("squashfs-root"):]
        if not path.startswith("/"):
            raise SystemExit(f"unexpected rootfs listing entry: {line!r}")
        paths.add(path)
    return paths


def verify_image(root, output):
    context = output / "ars2-validation-context"
    verify_context(context)
    image = output / "ars2-sysupgrade.img"
    if not image.is_file() or image.stat().st_size == 0:
        raise SystemExit("cached sysupgrade image is missing or empty")
    environment = dict(os.environ)
    environment["PATH"] = str(context / "bin") + os.pathsep + environment.get("PATH", "")
    environment["LD_LIBRARY_PATH"] = str(context / "lib") + os.pathsep + environment.get("LD_LIBRARY_PATH", "")
    environment["ARS2_WORK"] = str(root)
    signature = output / "ars2-ci.ucert"
    signature.unlink(missing_ok=True)
    run_checked([context / "bin/fwtool", "-q", "-s", signature, image], env=environment)
    extractor = subprocess.Popen(
        [str(context / "bin/fwtool"), "-q", "-T", "-s", "/dev/null", str(image)],
        stdout=subprocess.PIPE,
        env=environment,
    )
    verifier = subprocess.run(
        [
            str(context / "bin/ucert"),
            "-V",
            "-m",
            "-",
            "-c",
            str(signature),
            "-p",
            str(context / "key-build.pub"),
        ],
        stdin=extractor.stdout,
        env=environment,
    )
    if extractor.stdout is not None:
        extractor.stdout.close()
    extractor_status = extractor.wait()
    if extractor_status != 0 or verifier.returncode != 0:
        raise SystemExit("sysupgrade signature verification failed")
    run_checked(
        [
            sys.executable,
            root / "scripts-mac/make_rescue_pack.py",
            "ci",
            image,
            root / "ref/ars2-fwtable-base.bin",
            "408b95169a562b41bae850650287f5844580f5ad9b4b5dcfd0f9cd7c06d07481",
        ],
        env=environment,
    )
    target = root / ".build/istoreos/bin/targets/armsr/armv8"
    for name in GENERIC_OUTPUTS:
        if (target / name).exists():
            raise SystemExit(f"unexpected generic output: {name}")
    listing = run_checked(
        ["unsquashfs", "-ls", output / "ars2-p1-ci.pad.img"],
        text=True,
        capture_output=True,
    ).stdout
    (output / "ars2-rootfs-files.txt").write_text(listing, encoding="utf-8")
    rootfs = rootfs_paths(listing)
    if "/usr/bin/containerd-stress" in rootfs:
        raise SystemExit("containerd-stress must not be installed")
    profile = os.environ.get("ARS2_BUILD_PROFILE", "pure")
    if profile not in {"pure", "proxy-bundles"}:
        raise SystemExit(f"unsupported ARS2_BUILD_PROFILE: {profile}")
    config = (root / ".build/istoreos/.config").read_text(encoding="utf-8")
    if profile == "pure":
        for forbidden in PROXY_ROOTFS_FILES:
            if forbidden in rootfs:
                raise SystemExit(f"pure profile must not contain proxy bundle file: {forbidden}")
        for package in ("dnsmasq-full", "ruby", "ruby-yaml", "kmod-tun", "kmod-nft-tproxy", "kmod-nf-conntrack-netlink", "kmod-inet-diag", "xfrpc", "luci-app-xfrpc", "luci-app-openclash"):
            if f"CONFIG_PACKAGE_{package}=y" in config:
                raise SystemExit(f"pure profile must not select proxy package: {package}")
        if "CONFIG_PACKAGE_dnsmasq=y" not in config:
            raise SystemExit("pure profile marker is missing from the resolved build configuration")
    else:
        for required in PROXY_ROOTFS_FILES:
            if required not in rootfs:
                raise SystemExit(f"proxy-bundles profile missing required file: {required}")
    for required in REQUIRED_ROOTFS_FILES:
        if required not in rootfs:
            raise SystemExit(f"missing required rootfs file: {required}")
    if not any(re.fullmatch(r"/lib/modules/[^/]+/exfat\.ko", path) for path in rootfs):
        raise SystemExit("missing exfat.ko in rootfs")
    kernels = list((context / "kernel").glob("kernel-*.apk"))
    if len(kernels) != 1:
        raise SystemExit("validation context must contain exactly one kernel APK")
    match = re.fullmatch(r"kernel-([0-9.]+)~([0-9a-f]+)-r([0-9]+)\.apk", kernels[0].name)
    if not match:
        raise SystemExit("invalid kernel APK metadata")
    (output / "ars2-kernel-metadata.json").write_text(
        json.dumps({"kernel_vermagic": match[2]}) + "\n", encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--pack", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    output = root / "output"
    if args.pack:
        pack_context(root, output)
    verify_image(root, output)


if __name__ == "__main__":
    main()
