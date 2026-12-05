import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "istoreos-tree/target/linux/armsr/files/drivers/clk/clk-ars2-scpu.c"
DTS = ROOT / "rtd1296-ars2.dts"


class ReadOnlySCPUClockTest(unittest.TestCase):
    def test_clock_ops_only_expose_recalc_rate(self):
        text = SOURCE.read_text()
        match = re.search(r"static const struct clk_ops ars2_scpu_ops = \{(.*?)\};", text, re.S)
        self.assertIsNotNone(match)
        operations = match.group(1)
        self.assertIn(".recalc_rate = ars2_scpu_recalc_rate", operations)
        for operation in ("set_rate", "determine_rate", "round_rate", "enable", "disable"):
            self.assertNotIn(f".{operation}", operations)

    def test_driver_has_no_register_write_path(self):
        text = SOURCE.read_text()
        self.assertNotRegex(text, r"\b(?:write[bwlq]|iowrite(?:8|16|32|64)|clk_set_rate)\s*\(")
        self.assertNotIn("dev_pm_ops", text)

    def test_frequency_table_matches_rtd129x_encoding(self):
        text = SOURCE.read_text()
        match = re.search(r"ars2_scpu_rates\[\] = \{(.*?)\};", text, re.S)
        self.assertIsNotNone(match)
        entries = [
            ((int(n) << 11) | int(f), int(rate))
            for n, f, rate in re.findall(
                r"\{ \((\d+) << 11\) \| (\d+), (\d+) \}", match.group(1)
            )
        ]
        expected = [
            (34, 75, 1000000000), (37, 1517, 1100000000),
            (41, 910, 1200000000), (45, 303, 1300000000),
            (48, 1745, 1400000000), (52, 1137, 1500000000),
            (56, 531, 1600000000), (63, 1365, 1800000000),
            (41, 1024, 1200000000), (45, 1024, 1300000000),
            (48, 1744, 1503000000),
        ]
        self.assertEqual(entries, [((n << 11) | f, rate) for n, f, rate in expected])
        self.assertEqual(len({value for value, _ in entries}), len(entries))
        self.assertIn((0x1C213, 1600000000), entries)

    def test_invalid_frequency_and_divider_fail_closed(self):
        text = SOURCE.read_text()
        recalc = text.split("static unsigned long ars2_scpu_recalc_rate", 1)[1]
        self.assertIn("if (!rate)", recalc)
        self.assertIn("unknown frequency value", recalc)
        self.assertIn("case 0:\n\t\treturn rate;", recalc)
        self.assertIn("case 2:\n\t\treturn rate / 2;", recalc)
        self.assertIn("case 3:\n\t\treturn rate / 4;", recalc)
        self.assertIn("invalid divider code", recalc)
        self.assertIsNotNone(re.search(r"default:.*return 0;", recalc, re.S))

    def test_device_tree_exposes_only_the_verified_registers(self):
        text = DTS.read_text()
        match = re.search(r"clock-controller@500\s*\{(.*?)\};", text, re.S)
        self.assertIsNotNone(match)
        node = match.group(1)
        self.assertIn('compatible = "linkease,ars2-scpu-clock"', node)
        self.assertIn("reg = <0x500 0x20>, <0x30 0x4>", node)
        self.assertNotIn("0x9801d700", node.lower())


if __name__ == "__main__":
    unittest.main()
