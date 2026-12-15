#!/usr/bin/env python3
import hashlib
import os
import subprocess
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_dropbear_security import check_package


PATCH_SHA256 = "e6fc701f71a2478ed93cd0728b3010f58b85d2f48f1ea0cda62fc7971b1505d4"
PATCH = Path(__file__).resolve().with_name("dropbear-2025.89-r3-to-2026.95.patch")
OLD_VERSION = "PKG_VERSION:=2025.89\n"
OLD_RELEASE = "PKG_RELEASE:=3\n"
OLD_HASH = "PKG_HASH:=0d1f7ca711cfc336dc8a85e672cab9cfd8223a02fe2da0a4a7aeb58c9e113634\n"
NEW_VERSION = "PKG_VERSION:=2026.95\n"
NEW_HASH = "PKG_HASH:=931b8ed5e8f5493951af656bf0e52164e7cc49a073f8942fabb580472680ad36\n"


def git_environment(package):
    environment = os.environ.copy()
    ceilings = [str(package.resolve().parent), environment.get("GIT_CEILING_DIRECTORIES", "")]
    environment["GIT_CEILING_DIRECTORIES"] = os.pathsep.join(filter(None, ceilings))
    return environment


def apply_patch(package):
    command = ["git", "-c", "core.autocrlf=false", "apply", "--no-index", "--whitespace=nowarn"]
    command.extend(["--check", str(PATCH)])
    result = subprocess.run(command, cwd=package, capture_output=True, text=True, env=git_environment(package))
    if result.returncode:
        output = "\n".join(part for part in (result.stdout.strip(), result.stderr.strip()) if part)
        raise SystemExit(f"Dropbear backport rejected {package}:\n{output}")
    command.remove("--check")
    subprocess.run(command, cwd=package, check=True, env=git_environment(package))


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch_dropbear_cve_2026_146431.py PACKAGE_DIRECTORY")
    package = Path(sys.argv[1])
    if not package.is_dir():
        raise SystemExit(f"Dropbear package directory does not exist: {package}")
    if hashlib.sha256(PATCH.read_bytes()).hexdigest() != PATCH_SHA256:
        raise SystemExit("Dropbear backport payload hash mismatch")

    makefile = (package / "Makefile").read_text(encoding="utf-8")
    if NEW_VERSION in makefile or NEW_HASH in makefile:
        if makefile.count(NEW_VERSION) != 1 or makefile.count(NEW_HASH) != 1:
            raise SystemExit("Dropbear package has a partial or ambiguous 2026.95 update")
        command = ["git", "-c", "core.autocrlf=false", "apply", "--no-index", "--reverse", "--check", str(PATCH)]
        result = subprocess.run(command, cwd=package, capture_output=True, text=True, env=git_environment(package))
        if result.returncode:
            raise SystemExit("Dropbear 2026.95 package differs from the reviewed backport")
    else:
        for expected in (OLD_VERSION, OLD_RELEASE, OLD_HASH):
            if makefile.count(expected) != 1:
                raise SystemExit(f"Dropbear backport requires the pristine 2025.89-r3 input: {expected.strip()}")
        apply_patch(package)
    check_package(package)


if __name__ == "__main__":
    main()
