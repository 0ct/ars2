import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts-windows/ars2_stability.py"
SPEC = importlib.util.spec_from_file_location("ars2_stability", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class WindowsStabilityTest(unittest.TestCase):
    def record(self):
        return {
            "boot_id": "baseline", "sata_crc": "0", "critical_dmesg_count": "0",
            "jellyfin_health": "healthy", "scpu_hz": "800000000",
            "cpudvs_uv": "875000",
        }

    def test_remote_probe_is_read_only(self):
        for forbidden in (
            "sysupgrade", "reboot", "poweroff", "i2cset", "devmem",
            " of=/dev/", "scaling_setspeed", "uci set", "uci commit",
        ):
            self.assertNotIn(forbidden, MODULE.REMOTE)

    def test_valid_sample_passes(self):
        record = self.record()
        MODULE.validate(record, "baseline")

    def test_reboot_and_sata_crc_fail(self):
        with self.assertRaises(RuntimeError):
            MODULE.validate(self.record(), "different")
        record = self.record()
        record["sata_crc"] = "1"
        with self.assertRaises(RuntimeError):
            MODULE.validate(record, "baseline")


if __name__ == "__main__":
    unittest.main()
