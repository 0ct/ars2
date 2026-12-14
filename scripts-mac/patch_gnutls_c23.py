#!/usr/bin/env python3
import sys
from pathlib import Path


def main():
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    option = "TARGET_CFLAGS += -std=gnu23\n"
    anchor = "PKG_BUILD_FLAGS:=no-mips16\n"
    if option in text:
        if text.count(option) == 1 and text.count("PKG_RELEASE:=2\n") == 1:
            return
        raise SystemExit(f"unexpected partially patched gnutls Makefile in {path}")
    if text.count("PKG_VERSION:=3.8.5\n") != 1 or text.count("PKG_RELEASE:=1\n") != 1 or text.count(anchor) != 1:
        raise SystemExit(f"gnutls C23 compatibility patch did not apply to {path}")
    text = text.replace("PKG_RELEASE:=1\n", "PKG_RELEASE:=2\n", 1).replace(anchor, anchor + option, 1)
    path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
