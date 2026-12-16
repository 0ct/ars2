#!/usr/bin/env python3
import sys
from pathlib import Path


OLD_DEPENDS = '--info "depends:$$(foreach depends,$$(subst $$(comma),$$(space),$$(subst $$(space),,$$(subst $$(paren_right),,$$(subst $$(paren_left),,$$(Package/$(1)/DEPENDS))))),$$(depends))"'
NEW_DEPENDS = OLD_DEPENDS[:-1] + " $$(addprefix !,$$(CONFLICTS))\""


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch_apk_conflicts.py PACKAGE_PACK_MK")
    path = Path(sys.argv[1])
    text = path.read_bytes().decode("utf-8")
    old_count = text.count(OLD_DEPENDS)
    new_count = text.count(NEW_DEPENDS)
    if old_count == 0 and new_count == 1:
        return
    if old_count != 1 or new_count != 0:
        raise SystemExit(f"APK CONFLICTS patch did not apply to {path}")
    path.write_bytes(text.replace(OLD_DEPENDS, NEW_DEPENDS, 1).encode("utf-8"))


if __name__ == "__main__":
    main()
