import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "istoreos-tree/target/linux/armsr/patches-6.12/310-i2c-designware-ars2-polling.patch"
DTS = ROOT / "rtd1296-ars2.dts"
CONFIG = ROOT / "istoreos-tree/target/linux/armsr/armv8/config-6.12"


class ARS2I2CCandidateTest(unittest.TestCase):
    def test_polling_is_limited_to_ars2_compatible(self):
        text = PATCH.read_text()
        self.assertIn('of_device_is_compatible(device->of_node, "linkease,ars2-i2c")', text)
        self.assertIn("if (ars2 && irq == -ENXIO)", text)
        self.assertIn("dev->flags |= ACCESS_POLLING", text)
        self.assertIn("if (ars2) {", text)
        self.assertNotIn("wx,i2c-snps-model\",", DTS.read_text())

    def test_mux_patch_preserves_all_other_fields(self):
        text = PATCH.read_text()
        self.assertIn("#define ARS2_I2C_MUX_MASK GENMASK(25, 22)", text)
        self.assertIn("#define ARS2_I2C_MUX_VALUE (BIT(24) | BIT(22))", text)
        self.assertIn("(readl(mux) & ~ARS2_I2C_MUX_MASK)", text)
        self.assertNotIn("PFUNC", text)
        self.assertNotIn("reset_control_assert", text.split("if (ars2) {", 1)[1].split("}", 1)[0])

    def test_device_tree_has_no_fake_irq_or_reset(self):
        text = DTS.read_text()
        match = re.search(r"i2c@98007d00\s*\{(.*?)\};", text, re.S)
        self.assertIsNotNone(match)
        node = match.group(1)
        self.assertIn('compatible = "linkease,ars2-i2c", "snps,designware-i2c"', node)
        self.assertIn("reg = <0x98007d00 0x400>, <0x98007310 0x4>", node)
        self.assertIn("clocks = <&osc27M>", node)
        self.assertNotIn("interrupts", node)
        self.assertNotIn("resets", node)
        self.assertNotIn("cpu-supply", node)
        self.assertNotIn("system-power-controller", node)
        config = CONFIG.read_text()
        self.assertIn("CONFIG_I2C_DESIGNWARE_CORE=y", config)
        self.assertIn("CONFIG_I2C_DESIGNWARE_PLATFORM=y", config)
        self.assertNotIn("CONFIG_I2C_DESIGNWARE_MASTER", config)
        for driver in ("ALTERA", "IMX", "IMX_LPI2C", "RIIC", "SYNQUACER", "THUNDERX"):
            self.assertIn(f"# CONFIG_I2C_{driver} is not set", config)


if __name__ == "__main__":
    unittest.main()
