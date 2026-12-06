import importlib.util
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts-mac" / "patch_quickstart_home.py"
SPEC = importlib.util.spec_from_file_location("patch_quickstart_home", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class QuickStartPatchTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "source.txt"

    def test_replacement_is_applied_once(self):
        self.path.write_text("before old after", encoding="utf-8")
        MODULE.replace_required(self.path, "old", "new")
        self.assertEqual(self.path.read_text(encoding="utf-8"), "before new after")

    def test_already_patched_content_is_accepted(self):
        self.path.write_text("before new after", encoding="utf-8")
        MODULE.replace_required(self.path, "old", "new")
        self.assertEqual(self.path.read_text(encoding="utf-8"), "before new after")

    def test_changed_upstream_content_is_rejected(self):
        self.path.write_text("upstream changed", encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "unexpected QuickStart content"):
            MODULE.replace_required(self.path, "old", "new")

    def test_ambiguous_upstream_content_is_rejected(self):
        self.path.write_text("old old", encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "unexpected QuickStart content"):
            MODULE.replace_required(self.path, "old", "new")

    def test_temperature_summary_uses_cpu_temperature_value(self):
        self.path.write_text(MODULE.TEMPERATURE_SUMMARY_OLD, encoding="utf-8")
        MODULE.replace_required(
            self.path,
            MODULE.TEMPERATURE_SUMMARY_OLD,
            MODULE.TEMPERATURE_SUMMARY_NEW,
        )
        result = self.path.read_text(encoding="utf-8")
        self.assertIn('>0?f.cpuTemperature+"℃"', result)
        self.assertNotIn('>0?f+"℃"', result)

    def test_previous_bad_temperature_summary_is_upgraded(self):
        self.path.write_text(MODULE.TEMPERATURE_SUMMARY_BAD, encoding="utf-8")
        MODULE.replace_required(
            self.path,
            (MODULE.TEMPERATURE_SUMMARY_OLD, MODULE.TEMPERATURE_SUMMARY_BAD),
            MODULE.TEMPERATURE_SUMMARY_NEW,
        )
        self.assertEqual(self.path.read_text(encoding="utf-8"), MODULE.TEMPERATURE_SUMMARY_NEW)


if __name__ == "__main__":
    unittest.main()
