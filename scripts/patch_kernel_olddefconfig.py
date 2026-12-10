#!/usr/bin/env python3
import sys
from pathlib import Path

MARKER = '\t$(_SINGLE) [ -d $(LINUX_DIR)/user_headers ] || $(KERNEL_MAKE)'
INSERT = '\t$(_SINGLE)$(KERNEL_MAKE) olddefconfig\n'


def patch(text):
    if INSERT in text:
        return text
    if text.count(MARKER) != 1:
        raise SystemExit('unexpected kernel configure implementation')
    return text.replace(MARKER, INSERT + MARKER, 1)


def main():
    path = Path(sys.argv[1])
    path.write_bytes(patch(path.read_text(encoding='utf-8')).encode('utf-8'))


if __name__ == '__main__':
    main()
