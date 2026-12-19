#!/usr/bin/env python3
import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("build_profile", Path(__file__).with_name("build_profile.py"))
PROFILE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PROFILE)


def apply_profile(tree, fragment, profile):
    if profile not in {"pure", "proxy-bundles"}:
        raise ValueError(f"unsupported build profile: {profile}")
    base = tree / "target/linux/armsr/base-files"
    installer = base / "usr/sbin/ars2-openclash-install"
    lock = base / "usr/share/ars2/openclash-runtime.lock"
    xfrpc_paths = (
        "usr/lib/lua/luci/controller/admin/xfrpc.lua",
        "usr/lib/lua/luci/model/cbi/xfrpc.lua",
    )
    xfrpc_feed_pages = (
        tree / "feeds/luci/applications/luci-app-xfrpc/htdocs/luci-static/resources/view/xfrpc.js",
        tree / "feeds/luci/applications/luci-app-xfrpc/root/usr/share/luci/menu.d/luci-app-xfrpc.json",
    )
    overlay = ROOT / "istoreos-tree/target/linux/armsr/base-files"
    if profile == "proxy-bundles":
        proxy_fragment = (ROOT / "istoreos-tree/profiles/proxy-bundles.config.fragment").read_text(encoding="utf-8")
        current_fragment = fragment.read_text(encoding="utf-8")
        if proxy_fragment not in current_fragment:
            with fragment.open("a", encoding="utf-8") as output:
                output.write("\n" + proxy_fragment)
        installer.parent.mkdir(parents=True, exist_ok=True)
        installer_source = overlay / "usr/sbin/ars2-openclash-install"
        installer.write_bytes(installer_source.read_bytes())
        installer.chmod(installer_source.stat().st_mode & 0o777)
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_bytes((ROOT / "ref/openclash-runtime.lock").read_bytes())
        for relative in xfrpc_paths:
            source = overlay / relative
            destination = base / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(source.read_bytes())
        for path in xfrpc_feed_pages:
            path.unlink(missing_ok=True)
    else:
        installer.unlink(missing_ok=True)
        lock.unlink(missing_ok=True)
        for relative in xfrpc_paths:
            (base / relative).unlink(missing_ok=True)
    return profile


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: apply_build_profile.py ISTOREOS_ROOT CONFIG_FRAGMENT")
    profile = apply_profile(Path(sys.argv[1]), Path(sys.argv[2]), PROFILE.selected_profile())
    print(f"ARS2_BUILD_PROFILE={profile}")


if __name__ == "__main__":
    main()
