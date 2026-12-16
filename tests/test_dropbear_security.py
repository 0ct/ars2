import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("check_dropbear_security", ROOT / "scripts/check_dropbear_security.py")
SECURITY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SECURITY)
PATCH_SCRIPT = ROOT / "scripts-mac/patch_dropbear_cve_2026_146431.py"
PATCH = ROOT / "scripts-mac/dropbear-2025.89-r3-to-2026.95.patch"


class DropbearSecurityTest(unittest.TestCase):
    def make_package(self, root):
        package = root / "dropbear"
        (package / "patches").mkdir(parents=True)
        (package / "Makefile").write_text(
            "PKG_VERSION:=2026.95\n"
            "PKG_RELEASE:=1\n"
            f"PKG_HASH:={SECURITY.EXPECTED_HASH}\n"
            "CONFIGURE_ARGS += \\\n\t--enable-bundled-libtom\n",
            encoding="utf-8",
        )
        for name in SECURITY.EXPECTED_PATCHES:
            (package / "patches" / name).write_text("reviewed\n", encoding="utf-8")
        (package / "patches/600-allow-blank-root-password.patch").write_text(
            '&& (svr_opts.allowblankpass || !strcmp(ses.authstate.pw_name, "root"))\n',
            encoding="utf-8",
        )
        (package / "patches/100-pubkey_path.patch").write_text(
            "global_authkeys_dir\ncheckfileperm\n",
            encoding="utf-8",
        )
        return package

    def test_fixed_bundled_package_and_required_login_patches_pass(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = self.make_package(Path(temporary))
            SECURITY.check_package(package)

    def test_vulnerable_version_wrong_hash_and_system_libtom_fail(self):
        cases = (
            ("PKG_VERSION:=2026.95", "PKG_VERSION:=2025.89"),
            (f"PKG_HASH:={SECURITY.EXPECTED_HASH}", "PKG_HASH:=" + "0" * 64),
            ("--enable-bundled-libtom", "--disable-bundled-libtom"),
        )
        for old, new in cases:
            with self.subTest(old=old), tempfile.TemporaryDirectory() as temporary:
                package = self.make_package(Path(temporary))
                makefile = package / "Makefile"
                makefile.write_text(makefile.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
                with self.assertRaises(ValueError):
                    SECURITY.check_package(package)

    def test_stale_backports_and_removed_login_behavior_fail(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = self.make_package(Path(temporary))
            (package / "patches/0006-Rework-pubkey_options-struct.patch").write_text("stale\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "patch set mismatch"):
                SECURITY.check_package(package)
        with tempfile.TemporaryDirectory() as temporary:
            package = self.make_package(Path(temporary))
            (package / "patches/600-allow-blank-root-password.patch").write_text("removed\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "root blank-password"):
                SECURITY.check_package(package)

    def test_patch_payload_and_lifecycle_match_reviewed_upstream(self):
        self.assertEqual(
            hashlib.sha256(PATCH.read_bytes()).hexdigest(),
            "e6fc701f71a2478ed93cd0728b3010f58b85d2f48f1ea0cda62fc7971b1505d4",
        )
        payload = PATCH.read_text(encoding="utf-8")
        self.assertIn("PKG_VERSION:=2025.89", payload)
        self.assertIn("PKG_VERSION:=2026.95", payload)
        self.assertIn(f"PKG_HASH:={SECURITY.EXPECTED_HASH}", payload)
        for name in (
            "0001-Fix-incorrect-index-closing-listeners.patch",
            "0008-scp-fix-recursive-overwrite-check.patch",
            "910-signkey-fix-use-of-rsa-sha2-256-pubkeys.patch",
        ):
            self.assertIn(f"deleted file mode 100644\n", payload)
            self.assertIn(f"diff --git a/patches/{name} b/patches/{name}", payload)
        component = next(
            item for item in json.loads((ROOT / "components.json").read_text(encoding="utf-8"))["components"]
            if item["id"] == "dropbear-cve-2026-146431"
        )
        self.assertEqual(component["lifecycle"]["verify"], "tests/test_dropbear_security.py")
        self.assertEqual(component["lifecycle"]["upstream_pr"], "https://github.com/openwrt/openwrt/pull/27374")

    def test_strict_patch_rejects_vulnerable_or_unreviewed_input(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = self.make_package(Path(temporary))
            makefile = package / "Makefile"
            makefile.write_text(
                makefile.read_text(encoding="utf-8")
                .replace("PKG_VERSION:=2026.95", "PKG_VERSION:=2025.89")
                .replace(SECURITY.EXPECTED_HASH, "0" * 64),
                encoding="utf-8",
            )
            original = makefile.read_bytes()
            result = subprocess.run(
                [sys.executable, str(PATCH_SCRIPT), str(package)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("pristine 2025.89-r3", result.stderr)
            self.assertEqual(makefile.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
