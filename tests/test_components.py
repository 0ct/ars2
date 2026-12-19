import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sync_components", ROOT / "scripts/sync_components.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ComponentSyncTest(unittest.TestCase):
    def make_tree(self, root, profile="pure"):
        tree = root / "tree"
        manifest = json.loads((ROOT / "components.json").read_text(encoding="utf-8"))
        for component in manifest["components"]:
            if not component.get("allow_upstream_missing", False):
                (tree / component["upstream"]).mkdir(parents=True)
        for path in manifest["required_integrated"]:
            target = tree / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("integrated\n", encoding="utf-8")
        if profile == "proxy-bundles":
            for path in manifest["profile_paths"][profile]["required"]:
                target = tree / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("proxy\n", encoding="utf-8")
        return tree

    def test_integrated_tree_passes_and_forbidden_rescan_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            tree = self.make_tree(Path(temporary))
            report = MODULE.validate(ROOT, tree, final=True, profile="pure")
            self.assertEqual(report["status"], "PASS")
            rescan = tree / "bin/rescan_nic"
            rescan.parent.mkdir()
            rescan.write_text("generic\n", encoding="utf-8")
            report = MODULE.validate(ROOT, tree, final=True)
            self.assertEqual(report["status"], "FAIL")
            self.assertIn("forbidden integrated path is present: bin/rescan_nic", report["failures"])

    def test_missing_required_upstream_is_an_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            tree = self.make_tree(Path(temporary))
            target = tree / "feeds/nas_luci/luci/luci-app-quickstart"
            for child in list(target.iterdir()):
                child.unlink()
            target.rmdir()
            report = MODULE.validate(ROOT, tree)
            self.assertEqual(report["status"], "FAIL")
            self.assertTrue(any("quickstart" in failure for failure in report["failures"]))

    def test_pure_profile_excludes_proxy_components(self):
        with tempfile.TemporaryDirectory() as temporary:
            tree = self.make_tree(Path(temporary))
            manifest = json.loads((ROOT / "components.json").read_text(encoding="utf-8"))
            for path in manifest["profile_paths"]["pure"]["forbidden"]:
                target = tree / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("unexpected\\n", encoding="utf-8")
            report = MODULE.validate(ROOT, tree, final=True, profile="pure")
            self.assertEqual(report["status"], "FAIL")
            self.assertTrue(any("forbidden pure path" in failure for failure in report["failures"]))

    def test_proxy_profile_requires_proxy_components(self):
        with tempfile.TemporaryDirectory() as temporary:
            tree = self.make_tree(Path(temporary))
            report = MODULE.validate(ROOT, tree, final=True, profile="proxy-bundles")
            self.assertEqual(report["status"], "FAIL")
            self.assertTrue(any("required proxy-bundles path" in failure for failure in report["failures"]))

    def test_pure_profile_passes_when_proxy_paths_are_absent(self):
        with tempfile.TemporaryDirectory() as temporary:
            tree = self.make_tree(Path(temporary), profile="pure")
            report = MODULE.validate(ROOT, tree, final=True, profile="pure")
            self.assertEqual(report["status"], "PASS")
            self.assertEqual(report["profile"], "pure")

    def test_proxy_profile_passes_when_proxy_paths_are_present(self):
        with tempfile.TemporaryDirectory() as temporary:
            tree = self.make_tree(Path(temporary), profile="proxy-bundles")
            report = MODULE.validate(ROOT, tree, final=True, profile="proxy-bundles")
            self.assertEqual(report["status"], "PASS")
            self.assertEqual(report["profile"], "proxy-bundles")

    def test_component_paths_cannot_escape_the_tree(self):
        with self.assertRaises(ValueError):
            MODULE.safe_path(ROOT, "../outside")


if __name__ == "__main__":
    unittest.main()
