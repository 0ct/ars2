#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

KERNEL_PACKAGE = re.compile(r"kernel-(?P<version>[0-9.]+)~(?P<vermagic>[0-9a-f]+)-r(?P<release>[0-9]+)\.apk")


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--packages-dir", required=True)
    parser.add_argument("--apk", required=True)
    parser.add_argument("--keys-dir")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    packages = Path(args.packages_dir)
    output = Path(args.output)
    keys_dir = Path(args.keys_dir).resolve() if args.keys_dir else None
    if not packages.is_dir():
        raise SystemExit("packages directory does not exist")
    if output.exists():
        raise SystemExit("output already exists; remove the old generated repository first")
    if not (packages / "packages.adb").is_file():
        raise SystemExit("packages.adb is missing; run the package index target first")

    kernel_names = [path.name for path in packages.glob("kernel-*.apk")]
    if len(kernel_names) != 1:
        raise SystemExit("expected exactly one kernel APK")
    match = KERNEL_PACKAGE.fullmatch(kernel_names[0])
    if not match:
        raise SystemExit("unrecognized kernel APK name")

    package_files = sorted(packages.glob("*.apk"))
    if not package_files:
        raise SystemExit("no APK files found")

    apk = Path(args.apk)
    if not apk.is_file():
        raise SystemExit("host apk tool does not exist")
    index = json.loads(
        subprocess.check_output(
            [apk, "adbdump", "--format", "json", packages / "packages.adb"],
            text=True,
        )
    )["packages"]
    if len(index) != len(package_files):
        raise SystemExit(
            f"package index is stale: {len(index)} indexed versus {len(package_files)} APK files"
        )
    expected_dependency = (
        f"kernel={match.group('version')}~{match.group('vermagic')}-r{match.group('release')}"
    )
    mismatched = {
        package["name"]: package.get("depends", [])
        for package in index
        if package["name"].startswith("kmod-")
        and expected_dependency not in package.get("depends", [])
    }
    if mismatched:
        names = " ".join(sorted(mismatched)[:12])
        raise SystemExit(
            f"{len(mismatched)} kmod packages do not match {expected_dependency}: {names}"
        )
    if keys_dir:
        subprocess.run(
            [apk, "--keys-dir", str(keys_dir), "verify", packages / "packages.adb"],
            check=True,
        )

    def acl_errors(node):
        errors = set()
        if isinstance(node, dict):
            acl = node.get("acl", {})
            if acl.get("group") in {"wheel", "staff"}:
                errors.add(f"macOS group {acl['group']}")
            for xattr in acl.get("xattrs", []):
                if xattr.startswith("com.apple."):
                    errors.add(xattr.split("=", 1)[0])
            for value in node.values():
                errors.update(acl_errors(value))
        elif isinstance(node, list):
            for value in node:
                errors.update(acl_errors(value))
        return errors

    for package_file in package_files:
        package_data = json.loads(
            subprocess.check_output(
                [apk, "adbdump", "--format", "json", package_file],
                text=True,
            )
        )
        errors = acl_errors(package_data)
        if errors:
            raise SystemExit(
                f"{package_file.name} contains host metadata: {', '.join(sorted(errors))}"
            )

    kmod_count = sum(path.name.startswith(("kernel-", "kmod-")) for path in package_files)
    metadata = {
        "schema": 1,
        "kernel_version": match.group("version"),
        "kernel_release": int(match.group("release")),
        "kernel_vermagic": match.group("vermagic"),
        "kernel_package": kernel_names[0].replace("~", "."),
        "package_count": len(package_files),
        "kernel_kmod_count": kmod_count,
        "repository": "packages.adb",
    }

    temporary = output.with_name(output.name + ".tmp")
    if temporary.exists():
        raise SystemExit("temporary output already exists")
    temporary.mkdir(parents=True)
    try:
        sources = package_files + [packages / "packages.adb"]
        if (packages / "index.json").is_file():
            sources.append(packages / "index.json")
        for source in sources:
            shutil.copyfile(source, temporary / source.name.replace("~", "."))
        (temporary / "ars2-kmod-manifest.json").write_text(
            json.dumps(metadata, sort_keys=True, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        checksum_files = sorted(path for path in temporary.iterdir() if path.is_file())
        sums = "".join(f"{digest(path)}  {path.name}\n" for path in checksum_files)
        (temporary / "SHA256SUMS").write_text(sums, encoding="ascii")
        os.replace(temporary, output)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise

    print(
        f"ARS2 kmod repository: {output} "
        f"({len(package_files)} packages, {kmod_count} kernel/kmod, "
        f"vermagic {match.group('vermagic')})"
    )


if __name__ == "__main__":
    main()
