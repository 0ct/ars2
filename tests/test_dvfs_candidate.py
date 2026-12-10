import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "rtd1296-ars2.dts"
DVFS = ROOT / "istoreos-tree/target/linux/armsr/files/arch/arm64/boot/dts/realtek/rtd1296-ars2-dvfs.dts"
MAKEFILE = ROOT / "istoreos-tree/target/linux/armsr/image/Makefile"
CONFIG = ROOT / "istoreos-tree/target/linux/armsr/armv8/config-6.12"
TEST_SCRIPT = ROOT / "scripts-mac/test_dvfs_800_900.sh"


class ARS2DVFSCandidateTest(unittest.TestCase):
    def test_only_two_official_opps_and_voltages(self):
        text = DVFS.read_text(encoding="utf-8")
        opps = re.findall(r"opp-(\d+)mhz\s*\{.*?opp-hz = <0 (\d+)>.+?opp-microvolt = <(\d+)>.+?clock-latency-ns = <(\d+)>", text, re.S)
        self.assertEqual(opps, [
            ("800", "800000000", "875000", "150000"),
            ("900", "900000000", "900000", "150000"),
        ])
        self.assertNotIn("opp-1000", text)
        self.assertNotIn("opp-suspend", text)
        for cpu in range(4):
            node = re.search(rf"&cpu{cpu}\s*\{{(.*?)\}};", text, re.S)
            self.assertIsNotNone(node)
            self.assertIn("clocks = <&scpu_clock>", node.group(1))
            self.assertIn("cpu-supply = <&cpudvs>", node.group(1))
            self.assertIn("operating-points-v2 = <&ars2_opp_table>", node.group(1))

    def test_cpu_supply_uses_official_constraints(self):
        text = DVFS.read_text(encoding="utf-8")
        node = re.search(r"cpudvs: dc2\s*\{(.*?)\};", text, re.S)
        self.assertIsNotNone(node)
        body = node.group(1)
        self.assertIn("regulator-min-microvolt = <800000>", body)
        self.assertIn("regulator-max-microvolt = <1187500>", body)
        self.assertIn("regulator-boot-on", body)
        self.assertIn("regulator-always-on", body)
        self.assertNotIn("poweroff", text)

    def test_dvfs_dts_requires_both_explicit_switches(self):
        text = MAKEFILE.read_text(encoding="utf-8")
        condition = "ifeq ($(CONFIG_CLK_ARS2_SCPU_DVFS)-$(CONFIG_REGULATOR_ARS2_G2227_DVFS),y-y)"
        self.assertIn(condition, text)
        selected = text.split(condition, 1)[1].split("endif", 1)[0]
        self.assertIn("DEVICE_DTS := realtek/rtd1296-ars2-dvfs", selected)
        self.assertIn("else", selected)
        self.assertIn("DEVICE_DTS := realtek/rtd1296-ars2", selected)
        config = CONFIG.read_text(encoding="utf-8")
        self.assertIn("CONFIG_CLK_ARS2_SCPU_DVFS=y", config)
        self.assertIn("CONFIG_REGULATOR_ARS2_G2227_DVFS=y", config)
        self.assertIn("CONFIG_CPU_FREQ=y", config)
        self.assertIn("# CONFIG_CPU_FREQ_STAT is not set", config)
        self.assertIn("# CONFIG_CPU_FREQ_DEFAULT_GOV_PERFORMANCE is not set", config)
        self.assertIn("# CONFIG_CPU_FREQ_DEFAULT_GOV_POWERSAVE is not set", config)
        self.assertIn("# CONFIG_CPU_FREQ_DEFAULT_GOV_ONDEMAND is not set", config)
        self.assertIn("# CONFIG_CPU_FREQ_DEFAULT_GOV_CONSERVATIVE is not set", config)
        self.assertIn("# CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL is not set", config)
        self.assertIn("# CONFIG_CPU_FREQ_GOV_PERFORMANCE is not set", config)
        self.assertIn("# CONFIG_CPU_FREQ_GOV_POWERSAVE is not set", config)
        self.assertIn("# CONFIG_CPU_FREQ_GOV_ONDEMAND is not set", config)
        self.assertIn("# CONFIG_CPU_FREQ_GOV_CONSERVATIVE is not set", config)
        self.assertIn("# CONFIG_CPU_FREQ_GOV_SCHEDUTIL is not set", config)
        self.assertIn("CONFIG_CPU_FREQ_DEFAULT_GOV_USERSPACE=y", config)
        self.assertIn("CONFIG_CPU_FREQ_GOV_USERSPACE=y", config)
        self.assertIn("CONFIG_CPUFREQ_DT=y", config)
        self.assertIn("CONFIG_PM_OPP=y", config)
        self.assertIn("# CONFIG_COMMON_CLK_ROCKCHIP is not set", config)

    def test_default_dts_has_no_dvfs_consumers(self):
        text = BASE.read_text(encoding="utf-8")
        self.assertNotIn("operating-points-v2", text)
        self.assertNotIn("cpu-supply", text)
        pmic = re.search(r"pmic@12\s*\{(.*?)\};", text, re.S)
        self.assertIsNotNone(pmic)
        self.assertNotIn("dc2", pmic.group(1))
    def test_controlled_test_uses_only_cpufreq_and_checks_both_directions(self):
        script = TEST_SCRIPT.read_text(encoding="utf-8")
        self.assertIn('scaling_driver', script)
        self.assertIn('governor")" = userspace', script)
        self.assertIn('[ "$1" = 800000 ] && [ "$2" = 900000 ]', script)
        self.assertIn('echo 900000 > "$policy/scaling_setspeed"', script)
        self.assertIn('echo 800000 > "$policy/scaling_setspeed"', script)
        for expected in ("900000000", "900000", "800000000", "875000"):
            self.assertIn(expected, script)
        for forbidden in ("i2cset", "devmem", "sysupgrade", "reboot", " of=/dev/"):
            self.assertNotIn(forbidden, script)


if __name__ == "__main__":
    unittest.main()
