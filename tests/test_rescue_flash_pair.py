import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts-mac"
CANDIDATE = (SCRIPTS / "flash_i2c-g2227-readonly-local.sh").read_text()
BASELINE = (SCRIPTS / "flash_scpu-readonly-local.sh").read_text()


def assignment(script, name):
    match = re.search(rf"^{re.escape(name)}=([^;\n]+)", script, re.M)
    if not match:
        raise AssertionError(f"missing assignment: {name}")
    return match.group(1).strip('"')


class LocalCandidateRescuePairTest(unittest.TestCase):
    def test_source_and_target_hashes_cross_match(self):
        self.assertEqual(assignment(CANDIDATE, "P1_OLD"), assignment(BASELINE, "P1_WANT"))
        self.assertEqual(assignment(BASELINE, "P1_OLD"), assignment(CANDIDATE, "P1_WANT"))
        self.assertIn(assignment(BASELINE, "TAB_WANT"), assignment(CANDIDATE, "OLDS"))
        self.assertIn(assignment(CANDIDATE, "TAB_WANT"), assignment(BASELINE, "OLDS"))
        for script in (CANDIDATE, BASELINE):
            old_tables = assignment(script, "OLDS").split()
            self.assertEqual(len(old_tables), 2)
            self.assertTrue(all(re.fullmatch(r"[0-9a-f]{64}", value) for value in old_tables))
            self.assertNotIn(assignment(script, "TAB_WANT"), old_tables)
            self.assertNotEqual(assignment(script, "BAD"), assignment(script, "TAB_WANT"))

    def test_payloads_are_verified_before_table_commit(self):
        for script in (CANDIDATE, BASELINE):
            kernel = script.index('dd if="$K"')
            dtb = script.index('dd if="$D"')
            p1 = script.index('dd if="$P1"')
            table = script.index('dd if="$TAB"')
            self.assertLess(kernel, dtb)
            self.assertLess(dtb, p1)
            self.assertLess(p1, table)
            for readback in (
                'rb $KSEEK $KCOUNT "$K_WANT" kernel',
                'rb $DSEEK $DCOUNT "$D_WANT" dtb',
                'echo "p1 readback: $R"',
            ):
                self.assertLess(p1, script.index(readback))
                self.assertLess(script.index(readback), table)
            self.assertIn('rb $TSEEK 1 "$TAB_WANT" table', script[table:])

    def test_writes_are_limited_to_main_payload_regions(self):
        for script in (CANDIDATE, BASELINE):
            self.assertIn("KSEEK=69632", script)
            self.assertIn("DSEEK=13185", script)
            self.assertIn("TSEEK=12544", script)
            self.assertNotRegex(script, r"of=/dev/(?:mmcblk0p[023]|sda)")
            self.assertNotIn("sysupgrade -F", script)
            self.assertEqual(script.count("of=/dev/mmcblk0 bs=512"), 3)
            self.assertEqual(script.count("of=/dev/mmcblk0p1"), 1)


if __name__ == "__main__":
    unittest.main()
