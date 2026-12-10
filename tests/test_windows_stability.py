import contextlib
import importlib.util
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock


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
            "cpudvs_uv": "875000", "cpufreq_governor": "userspace",
        }

    def baseline(self):
        record = self.record()
        return {key: record[key] for key in MODULE.BASELINE_KEYS}

    def test_remote_probe_is_read_only(self):
        for forbidden in (
            "sysupgrade", "reboot", "poweroff", "i2cset", "devmem",
            " of=/dev/", "scaling_setspeed", "uci set", "uci commit",
        ):
            self.assertNotIn(forbidden, MODULE.REMOTE)

    def test_sata_probe_uses_model_instead_of_device_name(self):
        self.assertIn("QW521", MODULE.REMOTE)
        self.assertIn("device/model", MODULE.REMOTE)
        self.assertNotIn("/dev/sda", MODULE.REMOTE)

    def test_valid_sample_passes(self):
        MODULE.validate(self.record(), self.baseline())

    def test_reboot_and_sata_crc_fail(self):
        baseline = self.baseline()
        baseline["boot_id"] = "different"
        with self.assertRaises(RuntimeError):
            MODULE.validate(self.record(), baseline)
        record = self.record()
        record["sata_crc"] = "1"
        with self.assertRaises(RuntimeError):
            MODULE.validate(record, self.baseline())

    def test_frequency_voltage_and_governor_drift_fail(self):
        for key in ("scpu_hz", "cpudvs_uv", "cpufreq_governor"):
            with self.subTest(key=key):
                baseline = self.baseline()
                baseline[key] = "changed"
                with self.assertRaises(RuntimeError):
                    MODULE.validate(self.record(), baseline)

    def test_non_userspace_governor_fails(self):
        record = self.record()
        record["cpufreq_governor"] = "performance"
        baseline = self.baseline()
        baseline["cpufreq_governor"] = "performance"
        with self.assertRaises(RuntimeError):
            MODULE.validate(record, baseline)

    def run_once(self, probe, output):
        preflight = subprocess.CompletedProcess(["ssh"], 0)
        argv = [
            "ars2_stability.py", "--once", "--key", "unused",
            "--output", str(output),
        ]
        with mock.patch("sys.argv", argv), mock.patch.object(
            MODULE.subprocess, "run", side_effect=[preflight, probe]
        ) as run:
            MODULE.main()
        return run

    def test_remote_preflight_sends_bytes_without_crlf(self):
        record = self.record()
        probe = subprocess.CompletedProcess(
            ["ssh"], 0, stdout="".join(
                f"{key}={value}\n" for key, value in record.items()
            ), stderr="",
        )
        with tempfile.TemporaryDirectory() as directory:
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                run = self.run_once(probe, Path(directory) / "once.jsonl")
        self.assertIn("PASS: one read-only ARS2 sample", stdout.getvalue())
        preflight_input = run.call_args_list[0].kwargs["input"]
        self.assertIsInstance(preflight_input, bytes)
        self.assertNotIn(b"\r\n", preflight_input)
        command = run.call_args_list[0].args[0]
        known_hosts = next(
            arg.split("=", 1)[1] for arg in command
            if arg.startswith("UserKnownHostsFile=")
        )
        self.assertFalse(Path(known_hosts).exists())

    def test_failed_once_sample_does_not_pass(self):
        probe = subprocess.CompletedProcess(
            ["ssh"], 255, stdout="", stderr="connection failed",
        )
        with tempfile.TemporaryDirectory() as directory:
            stdout = io.StringIO()
            with self.assertRaises(SystemExit), contextlib.redirect_stdout(stdout):
                self.run_once(probe, Path(directory) / "once.jsonl")
        self.assertNotIn("PASS:", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
