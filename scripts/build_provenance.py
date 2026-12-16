#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path


SCHEMA = 1
INPUT_NAMES = ("upstream.lock", "components.json", "feed-install.json")
KERNEL_PACKAGE = re.compile(r"kernel-([0-9.]+)~([0-9a-f]+)-r[0-9]+\.apk")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def required_file(path):
    if not path.is_file():
        raise SystemExit(f"required provenance input is missing or not a file: {path}")
    return path


def input_sha256(path):
    required_file(path)
    try:
        data = path.read_bytes()
    except OSError as error:
        raise SystemExit(f"cannot read provenance input {path}: {error}") from None
    try:
        json.loads(data)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise SystemExit(f"invalid JSON provenance input: {path}") from None
    return hashlib.sha256(data).hexdigest()


def git_read(root, *arguments):
    environment = dict(os.environ)
    environment["GIT_OPTIONAL_LOCKS"] = "0"
    return subprocess.run(
        ["git", "-C", str(root), *arguments],
        capture_output=True,
        text=True,
        env=environment,
    )


def repository_state(root):
    top = git_read(root, "rev-parse", "--show-toplevel")
    if top.returncode or Path(top.stdout.strip()).resolve() != root:
        raise SystemExit(f"cannot establish ARS2 repository at {root}")
    head = git_read(root, "rev-parse", "--verify", "HEAD")
    commit = head.stdout.strip()
    if head.returncode or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", commit):
        raise SystemExit(f"cannot resolve ARS2 commit at {root}")
    status = git_read(root, "status", "--porcelain=v1", "--untracked-files=all")
    if status.returncode:
        raise SystemExit(f"cannot inspect ARS2 repository state at {root}")
    return {"commit": commit, "dirty": bool(status.stdout)}


def kernel_metadata(context):
    kernel_directory = context / "kernel"
    if not kernel_directory.is_dir():
        raise SystemExit(f"kernel package directory is missing: {kernel_directory}")
    kernels = sorted(path for path in kernel_directory.glob("kernel-*.apk") if path.is_file())
    if len(kernels) != 1:
        raise SystemExit(f"expected exactly one kernel APK, found {len(kernels)}")
    match = KERNEL_PACKAGE.fullmatch(kernels[0].name)
    if not match:
        raise SystemExit(f"invalid kernel APK metadata: {kernels[0].name}")
    return {"release": match[1], "vermagic": match[2]}


def build_provenance(root):
    root = root.resolve()
    output = root / "output"
    context = output / "ars2-validation-context"
    image = required_file(output / "ars2-sysupgrade.img")
    if image.stat().st_size == 0:
        raise SystemExit(f"firmware image is empty: {image}")
    rootfs_manifest = required_file(output / "ars2-rootfs-files.txt")
    signing_public_key = required_file(context / "key-build.pub")
    inputs = {name: input_sha256(root / name) for name in INPUT_NAMES}
    return {
        "schema": SCHEMA,
        "ars2": repository_state(root),
        "inputs": inputs,
        "kernel": kernel_metadata(context),
        "firmware": {
            "filename": image.name,
            "size": image.stat().st_size,
            "sha256": sha256(image),
        },
        "rootfs_manifest": {"sha256": sha256(rootfs_manifest)},
        "signing_public_key": {"sha256": sha256(signing_public_key)},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    output = args.output or root / "output/ars2-build-provenance.json"
    provenance = build_provenance(root)
    sources = [root / name for name in INPUT_NAMES]
    sources.extend(
        [
            root / "output/ars2-sysupgrade.img",
            root / "output/ars2-rootfs-files.txt",
            root / "output/ars2-validation-context/key-build.pub",
        ]
    )
    if output.resolve() in {source.resolve() for source in sources}:
        raise SystemExit("provenance output cannot overwrite an input")
    rendered = json.dumps(provenance, sort_keys=True, indent=2) + "\n"
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(rendered.encode("utf-8"))
    except OSError as error:
        raise SystemExit(f"cannot write provenance output {output}: {error}") from None


if __name__ == "__main__":
    main()
