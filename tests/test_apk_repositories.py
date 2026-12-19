import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "istoreos-tree/target/linux/armsr/base-files/usr/sbin/ars2-apk-repositories"
OFFICIAL = "https://downloads.openwrt.org/releases/25.12.6"


class ApkRepositoriesTest(unittest.TestCase):
    def setup_root(self, root, custom=None):
        repositories = root / "etc/apk/repositories.d"
        repositories.mkdir(parents=True)
        distfeeds = repositories / "distfeeds.list"
        distfeeds.write_text(
            "\n".join(
                (
                    f"{OFFICIAL}/targets/armsr/armv8/packages/packages.adb",
                    f"{OFFICIAL}/targets/armsr/armv8/kmods/6.12.112-1-test/packages.adb",
                    f"{OFFICIAL}/packages/aarch64_generic/base/packages.adb",
                    "https://istore.istoreos.com/repo-apk/all/compat/packages.adb",
                    "",
                )
            ),
            encoding="utf-8",
        )
        custom_path = repositories / "ars2-kmods.list"
        if custom is not None:
            custom_path.write_text(custom, encoding="utf-8")
        return distfeeds

    def run_script(self, root):
        environment = dict(os.environ, ARS2_ROOT=str(root))
        return subprocess.run(
            ["sh", str(SCRIPT)],
            env=environment,
            capture_output=True,
            text=True,
        )

    def test_custom_signed_repository_replaces_generated_target_and_kmods(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            distfeeds = self.setup_root(
                root,
                "# managed feed\nhttps://packages.example.invalid/ars2/6.12.94/packages.adb\n",
            )

            result = self.run_script(root)
            output = distfeeds.read_text(encoding="utf-8")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("/targets/armsr/armv8/packages/packages.adb", output)
            self.assertNotIn("/kmods/6.12.112-1-test/packages.adb", output)
            self.assertIn("/packages/aarch64_generic/base/packages.adb", output)
            self.assertIn("https://istore.istoreos.com/repo-apk/all/compat/packages.adb", output)

    def test_without_custom_repository_only_generated_kmods_are_removed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            distfeeds = self.setup_root(root)

            result = self.run_script(root)
            output = distfeeds.read_text(encoding="utf-8")

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("/targets/armsr/armv8/packages/packages.adb", output)
            self.assertNotIn("/kmods/6.12.112-1-test/packages.adb", output)
            self.assertIn("/packages/aarch64_generic/base/packages.adb", output)

    def test_multiple_custom_repositories_fail_closed_without_changing_distfeeds(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            distfeeds = self.setup_root(
                root,
                "https://one.example.invalid/packages.adb\nhttps://two.example.invalid/packages.adb\n",
            )
            original = distfeeds.read_bytes()

            result = self.run_script(root)

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(distfeeds.read_bytes(), original)

    def test_custom_repository_reconciliation_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            distfeeds = self.setup_root(
                root,
                "https://packages.example.invalid/ars2/packages.adb\n",
            )

            first = self.run_script(root)
            after_first = distfeeds.read_bytes()
            second = self.run_script(root)

            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(distfeeds.read_bytes(), after_first)


if __name__ == "__main__":
    unittest.main()
