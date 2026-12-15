import base64
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "tests/sata_remove_harness.c"
DRIVER = ROOT / "port/sata/ahci_rtk.c"
SCENARIOS = (
    "remove_after_release",
    "queued_before_hostinit",
    "repeated_remove",
    "running_before_remove",
    "normal_operation",
)
HEADERS = (
    "linux/kernel.h",
    "linux/module.h",
    "linux/kthread.h",
    "linux/platform_device.h",
    "linux/ahci_platform.h",
    "linux/libata.h",
    "linux/reset.h",
    "linux/io.h",
    "linux/delay.h",
    "linux/of_address.h",
    "linux/of_gpio.h",
    "linux/suspend.h",
    "scsi/scsi_device.h",
    "soc/realtek/rtk_chip.h",
    "ahci.h",
    "libata.h",
)


class ARS2SATARemoveLifecycleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = {}
        compiler = os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc")
        if compiler:
            with tempfile.TemporaryDirectory(prefix="ars2-sata-remove-") as directory:
                temp = Path(directory)
                cls._create_headers(temp / "include")
                executable = temp / "sata_remove_harness"
                compile_result = subprocess.run(
                    [
                        compiler,
                        "-std=gnu11",
                        "-Wall",
                        "-Wextra",
                        "-Wno-unused-parameter",
                        "-pthread",
                        f"-I{temp / 'include'}",
                        str(HARNESS),
                        "-o",
                        str(executable),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if compile_result.returncode:
                    raise AssertionError(
                        "C harness compilation failed\n"
                        + compile_result.stdout
                        + compile_result.stderr
                    )
                for scenario in SCENARIOS:
                    cls.results[scenario] = subprocess.run(
                        [str(executable), scenario],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
            return

        kiri = shutil.which("kiri") or shutil.which("kiri.exe")
        if not kiri:
            raise unittest.SkipTest("a C compiler or Kiri is required")
        script = cls._remote_script()
        for scenario in SCENARIOS:
            cls.results[scenario] = subprocess.run(
                [
                    kiri,
                    "machine",
                    "shell",
                    "ars2-verify",
                    "--",
                    "bash",
                    "-s",
                    "--",
                    scenario,
                ],
                input=script.encode("utf-8"),
                capture_output=True,
                check=False,
                timeout=60,
            )

    @staticmethod
    def _create_headers(directory):
        for header in HEADERS:
            path = directory / header
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("", encoding="utf-8")

    @staticmethod
    def _remote_script():
        harness = base64.b64encode(HARNESS.read_bytes()).decode("ascii")
        driver = base64.b64encode(DRIVER.read_bytes()).decode("ascii")
        header_commands = "\n".join(
            f'mkdir -p "$tmp/include/{PurePosixPath(header).parent}"; : > "$tmp/include/{header}"'
            for header in HEADERS
        )
        return f"""set -eu
scenario=$1
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/tests" "$tmp/port/sata"
printf '%s' '{harness}' | base64 -d > "$tmp/tests/sata_remove_harness.c"
printf '%s' '{driver}' | base64 -d > "$tmp/port/sata/ahci_rtk.c"
{header_commands}
gcc -std=gnu11 -Wall -Wextra -Wno-unused-parameter -pthread -I"$tmp/include" "$tmp/tests/sata_remove_harness.c" -o "$tmp/sata_remove_harness"
"$tmp/sata_remove_harness" "$scenario"
"""

    def assert_scenario(self, scenario):
        result = self.results[scenario]
        output = result.stdout + result.stderr
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="replace")
        self.assertEqual(result.returncode, 0, output)
        self.assertIn(f"{scenario} PASS", output)

    def test_remove_after_release(self):
        self.assert_scenario("remove_after_release")

    def test_queued_before_hostinit(self):
        self.assert_scenario("queued_before_hostinit")

    def test_repeated_remove(self):
        self.assert_scenario("repeated_remove")

    def test_running_before_remove(self):
        self.assert_scenario("running_before_remove")

    def test_normal_operation(self):
        self.assert_scenario("normal_operation")


if __name__ == "__main__":
    unittest.main()
