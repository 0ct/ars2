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
