import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("build_profile", ROOT / "scripts/build_profile.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
APPLY_SPEC = importlib.util.spec_from_file_location("apply_build_profile", ROOT / "scripts/apply_build_profile.py")
APPLY = importlib.util.module_from_spec(APPLY_SPEC)
APPLY_SPEC.loader.exec_module(APPLY)


class BuildProfileTest(unittest.TestCase):
    def test_default_profile_is_pure(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(MODULE.selected_profile(), "pure")

    def test_proxy_bundle_profile_requires_explicit_selection(self):
        with patch.dict("os.environ", {"ARS2_BUILD_PROFILE": "proxy-bundles"}):
            self.assertEqual(MODULE.selected_profile(), "proxy-bundles")

    def test_pure_profile_removes_bundled_installer_and_xfrpc_ui(self):
        with tempfile.TemporaryDirectory() as temporary:
            tree = Path(temporary)
            base = tree / "target/linux/armsr/base-files"
            installer = base / "usr/sbin/ars2-openclash-install"
            lock = base / "usr/share/ars2/openclash-runtime.lock"
            controller = base / "usr/lib/lua/luci/controller/admin/xfrpc.lua"
            model = base / "usr/lib/lua/luci/model/cbi/xfrpc.lua"
            for path in (installer, lock, controller, model):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("proxy\n", encoding="utf-8")
            feed_pages = (
                tree / "feeds/luci/applications/luci-app-xfrpc/htdocs/luci-static/resources/view/xfrpc.js",
                tree / "feeds/luci/applications/luci-app-xfrpc/root/usr/share/luci/menu.d/luci-app-xfrpc.json",
            )
            for path in feed_pages:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("upstream page\n", encoding="utf-8")
            fragment = tree / "config.fragment"
            fragment.write_text("base\n", encoding="utf-8")
            self.assertEqual(APPLY.apply_profile(tree, fragment, "pure"), "pure")
            self.assertEqual(fragment.read_text(encoding="utf-8"), "base\n")
            self.assertFalse(installer.exists())
            self.assertFalse(lock.exists())
            self.assertFalse(controller.exists())
            self.assertFalse(model.exists())
            self.assertEqual([path.read_text(encoding="utf-8") for path in feed_pages], ["upstream page\n"] * 2)

    def test_proxy_bundle_profile_stages_locked_assets_and_packages(self):
        with tempfile.TemporaryDirectory() as temporary:
            tree = Path(temporary)
            fragment = tree / "config.fragment"
            fragment.write_text("base\n", encoding="utf-8")
            base = tree / "target/linux/armsr/base-files"
            for relative in (
                "usr/lib/lua/luci/controller/admin/xfrpc.lua",
                "usr/lib/lua/luci/model/cbi/xfrpc.lua",
                "feeds/luci/applications/luci-app-xfrpc/htdocs/luci-static/resources/view/xfrpc.js",
                "feeds/luci/applications/luci-app-xfrpc/root/usr/share/luci/menu.d/luci-app-xfrpc.json",
            ):
                path = tree / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("ui\n", encoding="utf-8")
            self.assertEqual(APPLY.apply_profile(tree, fragment, "proxy-bundles"), "proxy-bundles")
            staged = tree / "target/linux/armsr/base-files"
            self.assertTrue((staged / "usr/sbin/ars2-openclash-install").is_file())
            self.assertTrue((staged / "usr/share/ars2/openclash-runtime.lock").is_file())
            self.assertTrue((staged / "usr/lib/lua/luci/controller/admin/xfrpc.lua").is_file())
            self.assertTrue((staged / "usr/lib/lua/luci/model/cbi/xfrpc.lua").is_file())
            self.assertFalse((tree / "feeds/luci/applications/luci-app-xfrpc/htdocs/luci-static/resources/view/xfrpc.js").exists())
            self.assertFalse((tree / "feeds/luci/applications/luci-app-xfrpc/root/usr/share/luci/menu.d/luci-app-xfrpc.json").exists())
            config = fragment.read_text(encoding="utf-8")
            self.assertIn("CONFIG_PACKAGE_xfrpc=y", config)
            self.assertIn("CONFIG_PACKAGE_luci-app-xfrpc=y", config)
            APPLY.apply_profile(tree, fragment, "proxy-bundles")
            self.assertEqual(fragment.read_text(encoding="utf-8").count("CONFIG_PACKAGE_xfrpc=y"), 1)

    def test_unknown_profile_fails_closed(self):
        with self.assertRaises(ValueError):
            MODULE.selected_profile("everything")


if __name__ == "__main__":
    unittest.main()
