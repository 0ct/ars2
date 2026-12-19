import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/ci_cache_decision.py"
SPEC = importlib.util.spec_from_file_location("ci_cache_decision", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class CacheDecisionTest(unittest.TestCase):
    def test_decision_table(self):
        cases = (
            ("false", "skipped", True, "cache miss"),
            ("true", "success", False, "validated cache hit"),
            ("true", "failure", True, "cached validation failure"),
            ("true", "skipped", True, "cached validation skipped"),
            ("true", "", True, "cached validation missing"),
            ("true", "cancelled", True, "cached validation cancelled"),
        )
        for cache_hit, validation, required, reason in cases:
            with self.subTest(cache_hit=cache_hit, validation=validation):
                self.assertEqual(
                    MODULE.decide(cache_hit, validation), (required, reason)
                )
        for cache_hit, validation in (("maybe", "success"), ("true", "timed_out")):
            with self.subTest(cache_hit=cache_hit, validation=validation):
                with self.assertRaises(ValueError):
                    MODULE.decide(cache_hit, validation)

    def test_cache_validation_failure_removes_only_output_and_writes_ci_outputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "output"
            output.mkdir()
            (output / "stale-image").write_text("bad", encoding="utf-8")
            unrelated = root / "keep.txt"
            unrelated.write_text("keep", encoding="utf-8")
            github_output = root / "github-output"
            github_summary = root / "summary"

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cache-hit", "true",
                    "--validation", "failure",
                    "--github-output", str(github_output),
                    "--github-summary", str(github_summary),
                ],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.stdout.strip(), "required=true")
            self.assertFalse(output.exists())
            self.assertEqual(unrelated.read_text(encoding="utf-8"), "keep")
            self.assertEqual(github_output.read_text(encoding="utf-8"), "required=true\n")
            self.assertIn(
                "Cached firmware validation was not successful (failure); rebuilding all firmware inputs.",
                github_summary.read_text(encoding="utf-8"),
            )

    def test_cached_validation_skipped_removes_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "output"
            output.mkdir()
            (output / "unvalidated-image").write_text("old", encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cache-hit", "true",
                    "--validation", "skipped",
                ],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.stdout.strip(), "required=true")
            self.assertFalse(output.exists())

    def test_missing_stale_output_is_already_cleaned(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "output"
            github_output = root / "github-output"

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cache-hit", "true",
                    "--validation", "failure",
                    "--github-output", str(github_output),
                ],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.stdout.strip(), "required=true")
            self.assertFalse(output.exists())
            self.assertEqual(github_output.read_text(encoding="utf-8"), "required=true\n")

    def test_symlink_output_cleanup_fails_without_touching_target(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "target"
            target.mkdir()
            sentinel = target / "keep"
            sentinel.write_text("keep", encoding="utf-8")
            (root / "output").symlink_to(target, target_is_directory=True)
            github_output = root / "github-output"

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cache-hit", "true",
                    "--validation", "failure",
                    "--github-output", str(github_output),
                ],
                cwd=root,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(sentinel.is_file())
            self.assertFalse(github_output.exists())

    def test_failed_cache_cleanup_does_not_report_successful_validation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "output"
            output.write_text("cannot remove as directory", encoding="utf-8")
            github_output = root / "github-output"
            github_summary = root / "summary"

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cache-hit", "true",
                    "--validation", "failure",
                    "--github-output", str(github_output),
                    "--github-summary", str(github_summary),
                ],
                cwd=root,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("failed to remove invalid cached output", result.stderr)
            self.assertFalse(github_output.exists())
            self.assertFalse(github_summary.exists())
            self.assertTrue(output.is_file())

    def test_cli_rejects_unknown_cache_state_without_writing_outputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "output"
            output.mkdir()
            (output / "keep").write_text("keep", encoding="utf-8")
            github_output = root / "github-output"
            summary = root / "summary"

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cache-hit", "maybe",
                    "--validation", "success",
                    "--github-output", str(github_output),
                    "--github-summary", str(summary),
                ],
                cwd=root,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(github_output.exists())
            self.assertFalse(summary.exists())
            self.assertTrue((output / "keep").is_file())

    def test_cache_miss_reports_build_requirement_without_output_cleanup(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "output"
            output.mkdir()
            sentinel = output / "old-cache"
            sentinel.write_text("old", encoding="utf-8")
            github_output = root / "github-output"
            summary = root / "summary"

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cache-hit", "false",
                    "--validation", "skipped",
                    "--github-output", str(github_output),
                    "--github-summary", str(summary),
                ],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.stdout.strip(), "required=true")
            self.assertEqual(github_output.read_text(encoding="utf-8"), "required=true\n")
            self.assertEqual(
                summary.read_text(encoding="utf-8"),
                "Firmware full build required: true (cache miss).\n",
            )
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "old")

    def test_cli_rejects_arbitrary_output_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            outside = root / "outside"
            outside.mkdir()
            sentinel = outside / "keep"
            sentinel.write_text("keep", encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cache-hit", "true",
                    "--validation", "failure",
                    "--output", str(outside),
                ],
                cwd=root,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(sentinel.is_file())

    def test_cache_miss_requires_build_without_deleting_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "output"
            output.mkdir()
            sentinel = output / "stale-image"
            sentinel.write_text("old", encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--cache-hit", "false",
                    "--validation", "skipped",
                ],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.stdout.strip(), "required=true")
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "old")


if __name__ == "__main__":
    unittest.main()
