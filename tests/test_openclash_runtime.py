import hashlib
import json
import os
import shutil
import subprocess
import tempfile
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
        self.assertNotIn("--force-overwrite", text)
        self.assertNotIn("/etc/init.d/openclash start", text)
        self.assertNotIn("/etc/init.d/openclash enable", text)
        self.assertIn("existing OpenClash configuration requires a separate migration plan", text)
        self.assertIn("kmod-nft-tproxy", text)
        self.assertIn("dnsmasq-full lacks nftset support", text)


class OpenClashRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.sh = shutil.which("sh")
        if not self.sh:
            self.skipTest("POSIX shell is unavailable")
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.root = self.base / "root"
        self.bundle = self.base / "bundle"
        self.bin = self.base / "bin"
        self.state = self.base / "state"
        for directory in (self.root, self.bundle, self.bin, self.state):
            directory.mkdir()
        self.plugin = self.bundle / "plugin.apk"
        self.archive = self.bundle / "core.gz"
        self.core = self.bundle / "clash_meta"
        self.plugin.write_bytes(b"test plugin\n")
        self.archive.write_bytes(b"test archive\n")
        self.core.write_text("#!/bin/sh\necho test-core\n", encoding="utf-8")
        lock = {
            "plugin": {
                "filename": self.plugin.name,
                "size": self.plugin.stat().st_size,
                "sha256": self.digest(self.plugin),
                "version": "test-plugin",
            },
            "core": {
                "filename": self.archive.name,
                "size": self.archive.stat().st_size,
                "sha256": self.digest(self.archive),
                "uncompressed_size": self.core.stat().st_size,
                "uncompressed_sha256": self.digest(self.core),
                "version": "test-core",
            },
        }
        lock_path = self.root / "usr/share/ars2/openclash-runtime.lock"
        lock_path.parent.mkdir(parents=True)
        lock_path.write_text(json.dumps(lock), encoding="utf-8")
        self.write_commands()

    @staticmethod
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def command(self, name, text):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + text, encoding="utf-8")
        path.chmod(0o755)

    def write_commands(self):
        self.command("jsonfilter", f"""case "$4" in
    @.plugin.filename) printf '%s\\n' plugin.apk ;;
    @.plugin.size) printf '%s\\n' {self.plugin.stat().st_size} ;;
    @.plugin.sha256) printf '%s\\n' {self.digest(self.plugin)} ;;
    @.plugin.version) printf '%s\\n' test-plugin ;;
    @.core.filename) printf '%s\\n' core.gz ;;
    @.core.size) printf '%s\\n' {self.archive.stat().st_size} ;;
    @.core.sha256) printf '%s\\n' {self.digest(self.archive)} ;;
    @.core.uncompressed_size) printf '%s\\n' {self.core.stat().st_size} ;;
    @.core.uncompressed_sha256) printf '%s\\n' {self.digest(self.core)} ;;
    @.core.version) printf '%s\\n' test-core ;;
    *) exit 1 ;;
esac
""")
        self.command("dnsmasq", "echo 'dnsmasq nftset'\n")
        self.command("dd", "printf '7f454c46'\n")
        self.command("hexdump", "cat\n")
        self.command("apk", """case "$1" in
    info)
        [ "$3" != luci-app-openclash ] || [ -f "$FAKE_STATE/package-installed" ]
        ;;
    add)
        echo add >> "$FAKE_STATE/apk.log"
        : > "$FAKE_STATE/package-installed"
        mkdir -p "$ARS2_ROOT/etc/config"
        [ -f "$ARS2_ROOT/etc/config/openclash" ] || echo default > "$ARS2_ROOT/etc/config/openclash"
        [ ! -f "$FAKE_STATE/fail-postinst" ]
        ;;
    del)
        echo "$*" >> "$FAKE_STATE/apk.log"
        rm -f "$FAKE_STATE/package-installed"
        ;;
    *) exit 2 ;;
esac
""")
        self.command("cp", """if [ -f "$FAKE_STATE/fail-core-copy" ] && [ "$2" = "$ARS2_ROOT/etc/openclash/core/.clash_meta.part" ]; then
    exit 1
fi
exec "$REAL_CP" "$@"
""")

    def run_installer(self):
        env = os.environ.copy()
        env.update({
            "ARS2_ROOT": self.root.as_posix(),
            "PATH": self.bin.as_posix() + os.pathsep + env["PATH"],
            "BUNDLE": self.bundle.as_posix(),
            "FAKE_STATE": self.state.as_posix(),
            "REAL_CP": shutil.which("cp").replace("\\", "/"),
            "REAL_SHA": shutil.which("sha256sum").replace("\\", "/"),
        })
        return subprocess.run(
            [self.sh, str(INSTALLER), self.bundle.as_posix()],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_postinst_failure_reinstalls_once_and_preserves_config(self):
        (self.state / "fail-postinst").touch()
        first = self.run_installer()
        self.assertNotEqual(first.returncode, 0)
        config = self.root / "etc/config/openclash"
        self.assertEqual(config.read_text(encoding="utf-8"), "default\n")
        config.write_text("custom\n", encoding="utf-8")
        (self.state / "fail-postinst").unlink()

        second = self.run_installer()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(config.read_text(encoding="utf-8"), "custom\n")
        log = (self.state / "apk.log").read_text(encoding="utf-8").splitlines()
        self.assertEqual(log, ["add", "del --scripts=no luci-app-openclash", "add"])
        self.assertEqual(
            (self.root / "etc/openclash/core/clash_meta").read_bytes(),
            self.core.read_bytes(),
        )

        third = self.run_installer()
        self.assertEqual(third.returncode, 0, third.stderr)
        self.assertEqual((self.state / "apk.log").read_text(encoding="utf-8").splitlines(), log)

    def test_core_copy_failure_resumes_without_reinstalling(self):
        (self.state / "fail-core-copy").touch()
        first = self.run_installer()
        self.assertNotEqual(first.returncode, 0)
        self.assertTrue((self.root / "etc/config/openclash").exists())
        (self.state / "fail-core-copy").unlink()

        second = self.run_installer()
        self.assertEqual(second.returncode, 0, second.stderr)
        log = (self.state / "apk.log").read_text(encoding="utf-8").splitlines()
        self.assertEqual(log, ["add"])
        third = self.run_installer()
        self.assertEqual(third.returncode, 0, third.stderr)
        self.assertEqual((self.state / "apk.log").read_text(encoding="utf-8").splitlines(), log)

    def test_existing_unowned_config_is_preserved_and_rejected(self):
        config = self.root / "etc/config/openclash"
        config.parent.mkdir(parents=True)
        config.write_text("existing\n", encoding="utf-8")
        result = self.run_installer()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("separate migration plan", result.stderr)
        self.assertEqual(config.read_text(encoding="utf-8"), "existing\n")
        self.assertFalse((self.state / "apk.log").exists())

    def test_invalid_cached_package_does_not_run_apk(self):
        self.plugin.write_bytes(b"corrupt\n")
        result = self.run_installer()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("mismatch", result.stderr)
        self.assertFalse((self.state / "apk.log").exists())


if __name__ == "__main__":
    unittest.main()
