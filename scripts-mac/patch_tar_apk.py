#!/usr/bin/env python3
import sys
from pathlib import Path


OLD_DEPENDENCIES = """  DEPENDS:=+PACKAGE_TAR_POSIX_ACL:libacl +PACKAGE_TAR_XATTR:libattr +PACKAGE_TAR_BZIP2:bzip2
  EXTRA_DEPENDS:=$(if $(CONFIG_PACKAGE_TAR_XZ),xz)
"""
NEW_DEPENDENCIES = """  DEPENDS:=+PACKAGE_TAR_POSIX_ACL:libacl +PACKAGE_TAR_XATTR:libattr +PACKAGE_TAR_BZIP2:bzip2
"""
REQUIRED_SELECTS = """\t\t\tselect PACKAGE_xz-utils
\t\t\tselect PACKAGE_xz
"""


def main():
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    if "EXTRA_DEPENDS" not in text:
        if text.count("PKG_RELEASE:=2\n") == 1 and text.count(NEW_DEPENDENCIES) == 1 and REQUIRED_SELECTS in text:
            return
        raise SystemExit(f"unexpected partially patched tar Makefile in {path}")
    if (
        text.count("PKG_VERSION:=1.35\n") != 1
        or text.count("PKG_RELEASE:=1\n") != 1
        or text.count(OLD_DEPENDENCIES) != 1
        or text.count(REQUIRED_SELECTS) != 1
    ):
        raise SystemExit(f"tar APK dependency patch did not apply to {path}")
    text = text.replace("PKG_RELEASE:=1\n", "PKG_RELEASE:=2\n", 1).replace(OLD_DEPENDENCIES, NEW_DEPENDENCIES, 1)
    path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
