#!/usr/bin/env python3
import sys
from pathlib import Path


def main():
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    option = "\t-DCMAKE_POLICY_VERSION_MINIMUM=3.5"
    if option in text:
        if text.count(option) != 1 or "PKG_RELEASE:=5" not in text:
            raise SystemExit(f"unexpected partially patched lzo Makefile in {path}")
        return
    old_release = "PKG_RELEASE:=4\n"
    old_options = """CMAKE_OPTIONS += \\
\t-DENABLE_SHARED=ON \\
\t-DENABLE_STATIC=ON \\
\t-DBUILD_TESTING=OFF
"""
    new_options = """CMAKE_OPTIONS += \\
\t-DENABLE_SHARED=ON \\
\t-DENABLE_STATIC=ON \\
\t-DBUILD_TESTING=OFF \\
\t-DCMAKE_POLICY_VERSION_MINIMUM=3.5
"""
    if text.count(old_release) != 1 or text.count(old_options) != 1:
        raise SystemExit(f"lzo CMake compatibility patch did not apply to {path}")
    text = text.replace(old_release, "PKG_RELEASE:=5\n", 1).replace(old_options, new_options, 1)
    path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
