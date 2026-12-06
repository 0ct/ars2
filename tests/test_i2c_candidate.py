import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "istoreos-tree/target/linux/armsr/patches-6.12/310-i2c-designware-ars2-polling.patch"
DTS = ROOT / "rtd1296-ars2.dts"
CONFIG = ROOT / "istoreos-tree/target/linux/armsr/armv8/config-6.12"


class ARS2I2CCandidateTest(unittest.TestCase):
    def test_polling_is_limited_to_ars2_compatible(self):
        text = PATCH.read_text(encoding="utf-8")
        self.assertIn('of_device_is_compatible(device->of_node, "linkease,ars2-i2c")', text)
        self.assertIn("irq = platform_get_irq_optional(pdev, 0)", text)
        self.assertIn("else\n+\t\tirq = platform_get_irq(pdev, 0)", text)
        self.assertIn("if (ars2 && irq == -ENXIO)", text)
        self.assertIn("dev->flags |= ACCESS_POLLING", text)
        self.assertIn("if (ars2) {", text)
        self.assertNotIn("wx,i2c-snps-model\",", DTS.read_text(encoding="utf-8"))

    def test_mux_patch_preserves_all_other_fields(self):
        text = PATCH.read_text(encoding="utf-8")
        self.assertIn("#define ARS2_I2C_MUX_MASK GENMASK(25, 22)", text)
        self.assertIn("#define ARS2_I2C_MUX_VALUE (BIT(24) | BIT(22))", text)
        self.assertIn("(readl(mux) & ~ARS2_I2C_MUX_MASK)", text)
        self.assertNotIn("PFUNC", text)
        self.assertNotIn("reset_control_assert", text.split("if (ars2) {", 1)[1].split("}", 1)[0])

    def test_device_tree_has_no_fake_irq_or_reset(self):
        text = DTS.read_text(encoding="utf-8")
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
        config = CONFIG.read_text(encoding="utf-8")
        self.assertIn("CONFIG_I2C_DESIGNWARE_CORE=y", config)
        self.assertIn("CONFIG_I2C_DESIGNWARE_PLATFORM=y", config)
        self.assertNotIn("CONFIG_I2C_DESIGNWARE_MASTER", config)
        for driver in ("ALTERA", "IMX", "IMX_LPI2C", "RIIC", "SYNQUACER", "THUNDERX"):
            self.assertIn(f"# CONFIG_I2C_{driver} is not set", config)
    def test_patch_hunk_counts_are_consistent(self):
        lines = PATCH.read_text(encoding="utf-8").splitlines()
        checked = 0
        for index, line in enumerate(lines):
            match = re.match(r"@@ -(\d+),(\d+) \+(\d+),(\d+) @@", line)
            if not match:
                continue
            declared_old, declared_new = int(match.group(2)), int(match.group(4))
            actual_old = actual_new = 0
            for following in lines[index + 1:]:
                if following.startswith(("@@ ", "--- a/", "diff ")):
                    break
                if following.startswith("-"):
                    actual_old += 1
                elif following.startswith("+"):
                    actual_new += 1
                else:
                    actual_old += 1
                    actual_new += 1
            self.assertEqual((actual_old, actual_new), (declared_old, declared_new))
            checked += 1
        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main()
