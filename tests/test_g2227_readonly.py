import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "istoreos-tree/target/linux/armsr/patches-6.12/311-regulator-ars2-g2227-readonly.patch"
DTS = ROOT / "rtd1296-ars2.dts"
CONFIG = ROOT / "istoreos-tree/target/linux/armsr/armv8/config-6.12"
VERIFY_SCRIPT = ROOT / "scripts-mac/verify_i2c_g2227.sh"


def driver_source():
    text = PATCH.read_text(encoding="utf-8")
    section = text.split("+++ b/drivers/regulator/ars2-g2227-readonly.c\n", 1)[1]
    return "\n".join(
        line[1:] for line in section.splitlines()
        if line.startswith("+") and not line.startswith("+++")
    )


class ARS2G2227ReadOnlyTest(unittest.TestCase):
    def test_voltage_table_matches_vendor_encoding(self):
        match = re.search(
            r"ars2_g2227_dc2_voltages\[\] = \{(.*?)\};", driver_source(), re.S
        )
        self.assertIsNotNone(match)
        values = [int(value) for value in re.findall(r"\d+", match.group(1))]
        self.assertEqual(values, [800000 + index * 12500 for index in range(32)])
        self.assertIn("G2227_REG_DC2_NRMVOLT\t0x10", driver_source())
        self.assertIn("G2227_DC2_NRMVOLT_MASK\t0x1f", driver_source())

    def test_probe_reads_version_before_dc2(self):
        source = driver_source()
        probe = source.split("static int ars2_g2227_probe", 1)[1]
        version = probe.index("i2c_smbus_read_byte_data(client, G2227_REG_VERSION)")
        dc2 = probe.index("i2c_smbus_read_byte_data(client, G2227_REG_DC2_NRMVOLT)")
        register = probe.index("devm_regulator_register")
        self.assertLess(version, dc2)
        self.assertLess(dc2, register)

    def test_default_driver_has_no_power_management_or_unconditional_write(self):
        source = driver_source()
        for forbidden in (
            "regmap", ".enable", ".disable", "poweroff", "pm_power_off",
            "sys_off", ".shutdown", ".suspend", ".resume", "mfd",
        ):
            self.assertNotIn(forbidden, source)
        self.assertIn("config.of_node = client->dev.of_node", source)
        self.assertIn(".of_match = \"dc2\"", source)
        self.assertIn("# CONFIG_REGULATOR_ARS2_G2227_DVFS is not set", CONFIG.read_text(encoding="utf-8"))
        operations = re.search(r"ars2_g2227_ops = \{(.*?)\};", source, re.S).group(1)
        self.assertIn("#ifdef CONFIG_REGULATOR_ARS2_G2227_DVFS", operations)
        self.assertIn(".set_voltage_sel = ars2_g2227_set_voltage_sel", operations)

    def test_dvfs_write_validates_preserves_and_verifies_selector(self):
        source = driver_source()
        block = source.split("#ifdef CONFIG_REGULATOR_ARS2_G2227_DVFS", 1)[1].split("#endif", 1)[0]
        self.assertIn("if (selector >= ARRAY_SIZE(ars2_g2227_dc2_voltages))", block)
        self.assertIn("mutex_lock(&g2227->lock)", block)
        self.assertIn("mutex_unlock(&g2227->lock)", block)
        self.assertIn("(value & ~G2227_DC2_NRMVOLT_MASK) | selector", block)
        self.assertIn("!= selector", block)
        self.assertIn("ret = -EIO", block)
        reads = [match.start() for match in re.finditer("i2c_smbus_read_byte_data", block)]
        write = block.index("i2c_smbus_write_byte_data")
        self.assertEqual(len(reads), 2)
        self.assertLess(reads[0], write)
        self.assertLess(write, reads[1])

    def test_device_tree_does_not_attach_cpu_supply(self):
        match = re.search(r"pmic@12\s*\{(.*?)\};", DTS.read_text(encoding="utf-8"), re.S)
        self.assertIsNotNone(match)
        node = match.group(1)
        self.assertIn('compatible = "linkease,ars2-g2227"', node)
        self.assertIn("reg = <0x12>", node)
        for forbidden in (
            "cpu-supply", "regulator-min-microvolt", "regulator-max-microvolt",
            "system-power-controller", "poweroff", "regulators",
        ):
            self.assertNotIn(forbidden, node)
        self.assertIn("CONFIG_REGULATOR_ARS2_G2227=y", CONFIG.read_text(encoding="utf-8"))
    def test_remote_validation_has_no_device_write_or_reboot(self):
        script = VERIFY_SCRIPT.read_text(encoding="utf-8")
        for forbidden in (
            "i2cset", "sysupgrade", "reboot", "poweroff", "shutdown",
            " of=/dev/", "uci set", "uci delete", "uci commit", "flash_",
        ):
            self.assertNotIn(forbidden, script)
        self.assertIn("i2c_smbus_read_byte_data", driver_source())
        self.assertIn("cat /sys/kernel/debug/clk/scpu/clk_rate", script)
        self.assertIn('cat "$regulator/microvolts"', script)


if __name__ == "__main__":
    unittest.main()
