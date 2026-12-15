#!/usr/bin/env python3
import argparse
import re
from pathlib import Path


EXPECTED_VERSION = "2026.95"
EXPECTED_RELEASE = "1"
EXPECTED_HASH = "931b8ed5e8f5493951af656bf0e52164e7cc49a073f8942fabb580472680ad36"
EXPECTED_PATCHES = {
    "100-pubkey_path.patch",
    "110-change_user.patch",
    "130-ssh_ignore_x_args.patch",
    "140-disable_assert.patch",
    "160-lto-jobserver.patch",
    "600-allow-blank-root-password.patch",
    "900-configure-hardening.patch",
    "901-bundled-libs-cflags.patch",
}


def single_value(text, name):
    values = re.findall(rf"(?m)^{re.escape(name)}:=(.*)$", text)
    if len(values) != 1:
        raise ValueError(f"Dropbear Makefile must contain exactly one {name}")
    return values[0]


def check_package(package):
    package = Path(package)
    makefile = package / "Makefile"
    text = makefile.read_text(encoding="utf-8")
    version = single_value(text, "PKG_VERSION")
    release = single_value(text, "PKG_RELEASE")
    source_hash = single_value(text, "PKG_HASH")
    if version != EXPECTED_VERSION:
        raise ValueError(f"Dropbear {version} is not the fixed {EXPECTED_VERSION} release")
    if release != EXPECTED_RELEASE:
        raise ValueError(f"Dropbear {EXPECTED_VERSION} must use upstream PKG_RELEASE {EXPECTED_RELEASE}")
    if source_hash != EXPECTED_HASH:
        raise ValueError(f"Dropbear {EXPECTED_VERSION} has an unexpected PKG_HASH")
    if text.count("\t--enable-bundled-libtom\n") != 1 or "--disable-bundled-libtom" in text:
        raise ValueError("Dropbear must build with its bundled, fixed libtomcrypt")

    patches = {path.name for path in (package / "patches").glob("*.patch")}
    if patches != EXPECTED_PATCHES:
        missing = sorted(EXPECTED_PATCHES - patches)
        unexpected = sorted(patches - EXPECTED_PATCHES)
        raise ValueError(f"Dropbear patch set mismatch: missing={missing}, unexpected={unexpected}")

    root_password = (package / "patches/600-allow-blank-root-password.patch").read_text(encoding="utf-8")
    if '|| !strcmp(ses.authstate.pw_name, "root")' not in root_password:
        raise ValueError("Dropbear root blank-password compatibility patch is missing its behavior")
    authorized_keys = (package / "patches/100-pubkey_path.patch").read_text(encoding="utf-8")
    if "global_authkeys_dir" not in authorized_keys or "checkfileperm" not in authorized_keys:
        raise ValueError("Dropbear authorized_keys path and permission checks are not preserved")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    args = parser.parse_args()
    try:
        check_package(args.package)
    except (OSError, ValueError) as error:
        raise SystemExit(f"Dropbear security check failed: {error}") from error


if __name__ == "__main__":
    main()
