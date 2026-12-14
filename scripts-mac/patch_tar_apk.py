#!/usr/bin/env python3
import sys
from pathlib import Path


def main():
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    old_release = "PKG_RELEASE:=1\n"
    old_dependencies = """  DEPENDS:=+PACKAGE_TAR_POSIX_ACL:libacl +PACKAGE_TAR_XATTR:libattr +PACKAGE_TAR_BZIP2:bzip2
  EXTRA_DEPENDS:=$(if $(CONFIG_PACKAGE_TAR_XZ),xz)
"""
    new_dependencies = """  DEPENDS:=+PACKAGE_TAR_POSIX_ACL:libacl +PACKAGE_TAR_XATTR:libattr +PACKAGE_TAR_BZIP2:bzip2 +PACKAGE_TAR_XZ:xz
"""
    if "EXTRA_DEPENDS" not in text:
        if text.count("PKG_RELEASE:=2\n") == 1 and text.count(new_dependencies) == 1:
            return
        raise SystemExit(f"unexpected partially patched tar Makefile in {path}")
    if text.count("PKG_VERSION:=1.35\n") != 1 or text.count(old_release) != 1 or text.count(old_dependencies) != 1:
        raise SystemExit(f"tar APK dependency patch did not apply to {path}")
    text = text.replace(old_release, "PKG_RELEASE:=2\n", 1).replace(old_dependencies, new_dependencies, 1)
    path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
