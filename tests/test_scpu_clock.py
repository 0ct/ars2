import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "istoreos-tree/target/linux/armsr/files/drivers/clk/clk-ars2-scpu.c"
DTS = ROOT / "rtd1296-ars2.dts"
CONFIG = ROOT / "istoreos-tree/target/linux/armsr/armv8/config-6.12"
CLOCK_PATCH = ROOT / "istoreos-tree/target/linux/armsr/patches-6.12/309-clk-ars2-scpu-readonly.patch"


class ReadOnlySCPUClockTest(unittest.TestCase):
    def test_clock_ops_gate_dvfs_operations(self):
        text = SOURCE.read_text(encoding="utf-8")
        match = re.search(r"static const struct clk_ops ars2_scpu_ops = \{(.*?)\};", text, re.S)
        self.assertIsNotNone(match)
        operations = match.group(1)
        self.assertIn(".recalc_rate = ars2_scpu_recalc_rate", operations)
        self.assertIn("#ifdef CONFIG_CLK_ARS2_SCPU_DVFS", operations)
        self.assertIn(".round_rate = ars2_scpu_round_rate", operations)
        self.assertIn(".set_rate = ars2_scpu_set_rate", operations)
        for operation in ("determine_rate", "enable", "disable"):
            self.assertNotIn(f".{operation}", operations)

    def test_readonly_path_and_dvfs_switch(self):
        text = SOURCE.read_text(encoding="utf-8")
        default_text = text.split("#ifdef CONFIG_CLK_ARS2_SCPU_DVFS", 1)[0]
        self.assertNotRegex(default_text, r"\b(?:write[bwlq]|iowrite(?:8|16|32|64)|clk_set_rate)\s*\(")
        self.assertNotIn("dev_pm_ops", text)
        self.assertIn("CONFIG_CLK_ARS2_SCPU_DVFS=y", CONFIG.read_text(encoding="utf-8"))
        dvfs = text.split("#ifdef CONFIG_CLK_ARS2_SCPU_DVFS", 1)[1].split("#endif", 1)[0]
        self.assertIsNone(re.search(r"writel\([\s\S]*?scpu->divider", dvfs))

    def test_dvfs_sequence_has_timeout_and_readback(self):
        text = SOURCE.read_text(encoding="utf-8")
        dvfs = text.split("#ifdef CONFIG_CLK_ARS2_SCPU_DVFS", 1)[1].split("#endif", 1)[0]
        update = dvfs.index("ARS2_SCPU_SSC_UPDATE,")
        frequency = dvfs.index("scpu->pll + ARS2_SCPU_FREQ_OFFSET);")
        enable = dvfs.index("ARS2_SCPU_SSC_ENABLE,")
        ready = dvfs.index("retry < ARS2_SCPU_SSC_RETRIES")
        self.assertLess(update, frequency)
        self.assertLess(frequency, enable)
        self.assertLess(enable, ready)
        self.assertIn("return -ETIME", dvfs)
        self.assertIn("ars2_scpu_recalc_rate(hw, parent_rate) != rate", dvfs)
        self.assertNotIn("clk_hw_get_rate(hw)", dvfs)
        self.assertIn("return -EIO", dvfs)
        divider_check = dvfs.index("readl(scpu->divider)")
        self.assertLess(divider_check, dvfs.index("ARS2_SCPU_SSC_UPDATE,"))
        self.assertIn("return -EOPNOTSUPP", dvfs)
        self.assertIn("spin_unlock_irqrestore", dvfs)
        self.assertIn("case 800000000", dvfs)
        self.assertIn("case 900000000", dvfs)
        self.assertIn("default:\n\t\treturn -EINVAL", dvfs)

    def test_frequency_table_matches_rtd129x_encoding(self):
        text = SOURCE.read_text(encoding="utf-8")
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
        text = SOURCE.read_text(encoding="utf-8")
        recalc = text.split("static unsigned long ars2_scpu_recalc_rate", 1)[1]
        self.assertIn("if (!rate)", recalc)
        self.assertIn("unknown frequency value", recalc)
        self.assertIn("case 0:\n\t\treturn rate;", recalc)
        self.assertIn("case 2:\n\t\treturn rate / 2;", recalc)
        self.assertIn("case 3:\n\t\treturn rate / 4;", recalc)
        self.assertIn("invalid divider code", recalc)
        self.assertIsNotNone(re.search(r"default:.*return 0;", recalc, re.S))

    def test_recalc_and_set_share_lock(self):
        text = SOURCE.read_text(encoding="utf-8")
        recalc = text.split("static unsigned long ars2_scpu_recalc_rate", 1)[1]
        lock = recalc.index("spin_lock_irqsave")
        divider = recalc.index("readl(scpu->divider)")
        frequency = recalc.index("readl(scpu->pll + ARS2_SCPU_FREQ_OFFSET)")
        unlock = recalc.index("spin_unlock_irqrestore")
        self.assertLess(lock, divider)
        self.assertLess(divider, frequency)
        self.assertLess(frequency, unlock)

    def test_dvfs_symbol_has_kconfig_definition(self):
        patch = CLOCK_PATCH.read_text(encoding="utf-8")
        self.assertIn("config CLK_ARS2_SCPU_DVFS", patch)
        self.assertIn("depends on ARCH_REALTEK", patch)
        self.assertIn("default configuration remains read-only", patch)

    def test_device_tree_exposes_only_the_verified_registers(self):
        text = DTS.read_text(encoding="utf-8")
        match = re.search(r"clock-controller@500\s*\{(.*?)\};", text, re.S)
        self.assertIsNotNone(match)
        node = match.group(1)
        self.assertIn('compatible = "linkease,ars2-scpu-clock"', node)
        self.assertIn("reg = <0x500 0x20>, <0x30 0x4>", node)
        self.assertNotIn("0x9801d700", node.lower())
        cpu0 = re.search(r"&cpu0\s*\{(.*?)\};", text, re.S)
        self.assertIsNotNone(cpu0)
        for forbidden in ("clocks", "cpu-supply", "operating-points"):
            self.assertNotIn(forbidden, cpu0.group(1))


if __name__ == "__main__":
    unittest.main()
