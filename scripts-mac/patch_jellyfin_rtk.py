#!/usr/bin/env python3
import argparse
from pathlib import Path

RTK_FUNCTION = '''rtk_hw_available() {
  local dev
  for dev in rpc0 rpc1 rpc2 rpc3 rpc4 rpc5 rpc6 rpc7 rpc100 uio250 uio251 uio252 uio253 ion ve3 vpu memalloc; do
    [ -e "/dev/$dev" ] || return 1
  done
}

'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("script")
    args = parser.parse_args()
    path = Path(args.script)
    text = path.read_text()
    if "rtk_hw_available()" not in text:
        marker = "get_image() {\n"
        if text.count(marker) != 1:
            raise SystemExit("get_image definition not found exactly once")
        text = text.replace(marker, RTK_FUNCTION + marker)
    old = "if grep -Eq ',rtd-?129.$' /proc/device-tree/compatible 2>/dev/null; then"
    new = "if rtk_hw_available && grep -Eq ',rtd-?129.$' /proc/device-tree/compatible 2>/dev/null; then"
    if old in text:
        if text.count(old) != 1:
            raise SystemExit("unexpected RTD detection count")
        text = text.replace(old, new)
    elif new not in text:
        raise SystemExit("RTD detection line not found")
    path.write_text(text)


if __name__ == "__main__":
    main()
