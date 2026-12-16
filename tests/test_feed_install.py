import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("install_feeds", ROOT / "scripts/install_feeds.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class FeedInstallTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.tree = self.root / "tree"
        self.tree.mkdir()
        self.manifest_path = self.root / "feed-install.json"
        self.manifest = {"schema": 1, "selected": ["alpha", "zeta"], "metadata_only": ["libev"]}
        self.write_manifest()
        self.write_tree(
            "CONFIG_PACKAGE_alpha=y\nCONFIG_PACKAGE_zeta=m\nCONFIG_PACKAGE_virtual=y\n",
            "Package: alpha\nPackage: zeta\n",
        )

    def write_manifest(self, manifest=None):
        value = self.manifest if manifest is None else manifest
        self.manifest_path.write_text(json.dumps(value), encoding="utf-8")

    def write_tree(self, config, packageinfo):
        (self.tree / ".config").write_text(config, encoding="utf-8")
        (self.tree / "tmp").mkdir(exist_ok=True)
        (self.tree / "tmp" / ".packageinfo").write_text(packageinfo, encoding="utf-8")

    def run_check(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            result = MODULE.main([
                "--tree", str(self.tree),
                "--manifest", str(self.manifest_path),
                "--check-config",
            ])
        return result, stdout.getvalue(), stderr.getvalue()

    def test_valid_manifest_installs_selected_and_metadata_packages(self):
        manifest = MODULE.load_manifest(self.manifest_path)
        self.assertEqual(manifest, self.manifest)
        with mock.patch.object(MODULE.subprocess, "run") as run:
            result = MODULE.main(["--tree", str(self.tree), "--manifest", str(self.manifest_path)])
        self.assertEqual(result, 0)
        run.assert_called_once_with(
            ["./scripts/feeds", "install", "alpha", "zeta", "libev"],
            cwd=self.tree,
            check=True,
        )

    def test_invalid_duplicate_unsorted_and_overlapping_manifests_fail(self):
        cases = (
            ("invalid", {"schema": 1, "selected": ["../alpha"], "metadata_only": []}, "invalid package name"),
            ("duplicate", {"schema": 1, "selected": ["alpha", "alpha"], "metadata_only": []}, "duplicate package"),
            ("unsorted", {"schema": 1, "selected": ["zeta", "alpha"], "metadata_only": []}, "must be sorted"),
            ("overlap", {"schema": 1, "selected": ["alpha"], "metadata_only": ["alpha"]}, "overlap"),
        )
        for name, manifest, message in cases:
            with self.subTest(name=name):
                self.write_manifest(manifest)
                with self.assertRaisesRegex(ValueError, message):
                    MODULE.load_manifest(self.manifest_path)

    def test_check_config_passes_and_ignores_non_package_symbols(self):
        result, stdout, stderr = self.run_check()
        self.assertEqual(result, 0)
        self.assertIn("matches 2 selected packages", stdout)
        self.assertEqual(stderr, "")

    def test_check_config_reports_missing_and_unexpected_packages(self):
        self.write_tree(
            "CONFIG_PACKAGE_alpha=y\nCONFIG_PACKAGE_beta=y\nCONFIG_PACKAGE_virtual=y\n",
            "Package: alpha\nPackage: beta\nPackage: zeta\n",
        )
        result, stdout, stderr = self.run_check()
        self.assertEqual(result, 1)
        self.assertEqual(stdout, "")
        self.assertIn("missing selected package: zeta", stderr)
        self.assertIn("unexpected selected package: beta", stderr)
        self.assertNotIn("virtual", stderr)

    def test_check_config_fails_clearly_when_input_is_missing(self):
        (self.tree / ".config").unlink()
        result, stdout, stderr = self.run_check()
        self.assertEqual(result, 2)
        self.assertEqual(stdout, "")
        self.assertIn(".config", stderr)


if __name__ == "__main__":
    unittest.main()
