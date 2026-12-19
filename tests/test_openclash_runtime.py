import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "ref/openclash-runtime.lock"
INSTALLER = ROOT / "istoreos-tree/target/linux/armsr/base-files/usr/sbin/ars2-openclash-install"


class OpenClashRuntimeTest(unittest.TestCase):
    def test_release_lock_has_bounded_https_assets(self):
        lock = json.loads(LOCK.read_text(encoding="utf-8"))
        self.assertEqual(lock["schema"], 1)
        self.assertEqual(lock["mode"], "fw4-nftables-fake-ip-tproxy")
        for section in ("plugin", "core"):
            asset = lock[section]
            self.assertTrue(asset["url"].startswith("https://github.com/"))
            self.assertRegex(asset["filename"], r"^[A-Za-z0-9._-]+$")
            self.assertGreater(asset["size"], 0)
            self.assertRegex(asset["sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(lock["plugin"]["version"], r"^[0-9.]+$")
        self.assertRegex(lock["core"]["version"], r"^[0-9.]+$")
        self.assertGreater(lock["core"]["uncompressed_size"], lock["core"]["size"])
        self.assertRegex(lock["core"]["uncompressed_sha256"], r"^[0-9a-f]{64}$")

    def test_installer_verifies_before_installing_and_does_not_start_proxy(self):
        text = INSTALLER.read_text(encoding="utf-8")
        self.assertIn("verify_file \"$plugin\"", text)
        self.assertLess(text.index("verify_file \"$plugin\""), text.index("apk add"))
        self.assertNotIn("--allow-untrusted", text)
        self.assertNotIn("--force-overwrite", text)
        self.assertNotIn("/etc/init.d/openclash start", text)
        self.assertNotIn("/etc/init.d/openclash enable", text)
        self.assertIn("existing OpenClash configuration requires a separate migration plan", text)
        self.assertIn("kmod-nft-tproxy", text)
        self.assertIn("dnsmasq-full lacks nftset support", text)


if __name__ == "__main__":
    unittest.main()
