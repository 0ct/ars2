import copy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sync_components", ROOT / "scripts/sync_components.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ComponentSyncTest(unittest.TestCase):
    def make_tree(self, root):
        tree = root / "tree"
        manifest = json.loads((ROOT / "components.json").read_text(encoding="utf-8"))
        for component in manifest["components"]:
            if not component.get("allow_upstream_missing", False):
                (tree / component["upstream"]).mkdir(parents=True, exist_ok=True)
        for path in manifest["required_integrated"]:
            target = tree / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("integrated\n", encoding="utf-8")
        return tree

    def make_cli_fixture(self, root):
        root.mkdir()
        component = {
            "id": "example",
            "strategy": "overlay",
            "local": "local/example",
            "upstream": "target/example",
        }
        manifest = {"schema": 1, "components": [component]}
        (root / "components.json").write_text(json.dumps(manifest), encoding="utf-8")
        local = root / component["local"]
        local.parent.mkdir(parents=True)
        local.write_text("local\n", encoding="utf-8")
        return component

    def run_sync_cli(self, root, tree, *arguments):
        environment = os.environ.copy()
        environment["ISTOREOS"] = str(tree)
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/sync_components.py"), "--root", str(root), *arguments],
            capture_output=True,
            text=True,
            env=environment,
        )

    def test_cli_uses_istoreos_when_tree_is_not_explicit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            component = self.make_cli_fixture(root)
            custom_tree = root / "custom-tree"
            (custom_tree / component["upstream"]).mkdir(parents=True)
            self.assertFalse((root / ".build/istoreos").exists())

            result = self.run_sync_cli(root, custom_tree, "--check")

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], "PASS")

    def test_cli_explicit_tree_takes_precedence_over_istoreos(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            component = self.make_cli_fixture(root)
            explicit_tree = root / "explicit-tree"
            (explicit_tree / component["upstream"]).mkdir(parents=True)

            result = self.run_sync_cli(
                root,
                root / "missing-environment-tree",
                "--check",
                "--tree",
                str(explicit_tree),
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], "PASS")

    def test_all_fourteen_strict_patches_have_valid_lifecycles(self):
        manifest = json.loads((ROOT / "components.json").read_text(encoding="utf-8"))
        strict = [component for component in manifest["components"] if component["strategy"] == "strict-patch"]
        self.assertEqual(len(strict), 14)
        for component in strict:
            with self.subTest(component=component["id"]):
                self.assertEqual(
                    set(component["lifecycle"]),
                    {"reason", "verify", "remove_when", "upstream_pr"},
                )
                MODULE.validate_lifecycle(ROOT, component)

    def test_integrated_tree_passes_and_forbidden_rescan_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            tree = self.make_tree(Path(temporary))
            report = MODULE.validate(ROOT, tree, final=True)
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

    def make_feed_fixture(self, root):
        root.mkdir()
        component = {
            "id": "remote-feed",
            "strategy": "feed",
            "feed": "ars2",
            "package": "luci-app-ars2-xfrpc",
            "upstream": "feeds/packages/net/xfrpc",
        }
        manifest = {"schema": 1, "components": [component]}
        (root / "components.json").write_text(json.dumps(manifest), encoding="utf-8")
        lock = {
            "feeds": [{
                "name": "ars2",
                "repository": "https://github.com/0ct/ars2-feed.git",
                "commit": "e46690e50b498f8d9323eb8ae5b0233b318f5a07",
            }],
        }
        (root / "upstream.lock").write_text(json.dumps(lock), encoding="utf-8")
        tree = root / "tree"
        (tree / component["upstream"]).mkdir(parents=True)
        integrated = tree / "package/feeds/ars2/luci-app-ars2-xfrpc"
        integrated.mkdir(parents=True)
        (integrated / "Makefile").write_text("integrated\n", encoding="utf-8")
        return component, tree

    def test_remote_feed_requires_lock_and_integrated_package(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            component, tree = self.make_feed_fixture(root)
            report = MODULE.validate(root, tree)
            self.assertEqual(report["status"], "PASS")
            entry = report["components"][0]
            self.assertEqual(entry["feed_commit"], "e46690e50b498f8d9323eb8ae5b0233b318f5a07")
            self.assertEqual(entry["integrated"], "package/feeds/ars2/luci-app-ars2-xfrpc")
            self.assertNotIn("local_sha256", entry)

            lock = json.loads((root / "upstream.lock").read_text(encoding="utf-8"))
            lock["feeds"] = []
            (root / "upstream.lock").write_text(json.dumps(lock), encoding="utf-8")
            report = MODULE.validate(root, tree)
            self.assertEqual(report["status"], "FAIL")
            self.assertIn("missing locked feed commit for remote-feed: ars2", report["failures"])

            (root / "upstream.lock").write_text(json.dumps({"feeds": [{
                "name": "ars2",
                "commit": "e46690e50b498f8d9323eb8ae5b0233b318f5a07",
            }]}), encoding="utf-8")
            shutil.rmtree(tree / "package/feeds/ars2/luci-app-ars2-xfrpc")
            report = MODULE.validate(root, tree)
            self.assertEqual(report["status"], "FAIL")
            self.assertIn(
                "missing integrated feed package for remote-feed: package/feeds/ars2/luci-app-ars2-xfrpc",
                report["failures"],
            )

    def test_remote_feed_fields_are_validated(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            component, tree = self.make_feed_fixture(root)
            for field, value in (
                ("feed", None),
                ("package", None),
                ("feed", "../ars2"),
                ("package", "nested/package"),
            ):
                with self.subTest(field=field, value=value):
                    broken = dict(component)
                    if value is None:
                        del broken[field]
                    else:
                        broken[field] = value
                    manifest = {"schema": 1, "components": [broken]}
                    (root / "components.json").write_text(json.dumps(manifest), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        MODULE.validate(root, tree)

    def test_invalid_strict_patch_lifecycles_fail_at_both_input_boundaries(self):
        missing = object()
        cases = [
            ("missing-lifecycle", None, missing),
            ("missing-reason", "reason", missing),
            ("missing-verify", "verify", missing),
            ("missing-remove_when", "remove_when", missing),
            ("missing-upstream_pr", "upstream_pr", missing),
            ("empty-reason", "reason", "  \n"),
            ("empty-verify", "verify", ""),
            ("empty-remove_when", "remove_when", ""),
            ("missing-test", "verify", "tests/test_missing.py"),
            ("escaping-test", "verify", "../outside/test_lifecycle.py"),
            ("http-upstream-pr", "upstream_pr", "http://github.com/0ct/ars2/pull/2"),
            ("empty-upstream-pr", "upstream_pr", ""),
            ("invalid-upstream-pr", "upstream_pr", "not-a-url"),
        ]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            component = {
                "id": "example",
                "strategy": "strict-patch",
                "local": "patch.py",
                "upstream": "target/example",
                "patch_args": ["Makefile"],
                "lifecycle": {
                    "reason": "Exercise lifecycle validation.",
                    "verify": "tests/test_lifecycle.py",
                    "remove_when": "The upstream behavior is equivalent.",
                    "upstream_pr": None,
                },
            }
            (root / "patch.py").write_text("patch\n", encoding="utf-8")
            (root / "tests").mkdir()
            (root / "tests/test_lifecycle.py").write_text("test\n", encoding="utf-8")
            tree = root / "tree"
            (tree / component["upstream"]).mkdir(parents=True)
            base = root / "base"
            candidate = root / "candidate"
            base.mkdir()
            candidate.mkdir()
            for name, field, value in cases:
                broken = copy.deepcopy(component)
                if field is None:
                    del broken["lifecycle"]
                elif value is missing:
                    del broken["lifecycle"][field]
                else:
                    broken["lifecycle"][field] = value
                manifest = {"schema": 1, "components": [broken]}
                (root / "components.json").write_text(json.dumps(manifest), encoding="utf-8")
                for boundary in ("validate", "preflight"):
                    with self.subTest(case=name, boundary=boundary):
                        with self.assertRaises(MODULE.PreflightError) as caught:
                            if boundary == "validate":
                                MODULE.validate(root, tree)
                            else:
                                MODULE.preflight(root, base, candidate)
                        self.assertEqual(caught.exception.code, "input_error")

    def test_component_paths_cannot_escape_the_tree(self):
        with self.assertRaises(ValueError):
            MODULE.safe_path(ROOT, "../outside")


if __name__ == "__main__":
    unittest.main()
