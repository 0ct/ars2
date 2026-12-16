import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "istoreos-tree/target/linux/armsr/base-files/usr/sbin/ars2-apk-overlay-reconcile"


class ApkOverlayRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.sh = shutil.which("sh")
        if not self.sh:
            self.skipTest("POSIX shell is unavailable")
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "root"
        self.rom = self.root / "rom"
        self.overlay = self.root / "overlay"
        self.upper = self.overlay / "upper"
        self.active_db = self.root / "lib/apk/db/installed"
        self.active_world = self.root / "etc/apk/world"
        self.rom_db = self.rom / "lib/apk/db/installed"
        self.rom_world = self.rom / "etc/apk/world"
        self.upper_db = self.upper / "lib/apk/db/installed"
        self.upper_world = self.upper / "etc/apk/world"
        for directory in (
            self.active_db.parent,
            self.active_world.parent,
            self.rom_db.parent,
            self.rom_world.parent,
            self.upper_db.parent,
            self.upper_world.parent,
            self.upper / "lib/apk/packages",
        ):
            directory.mkdir(parents=True, exist_ok=True)
        self.old_db = self.database("6.12.94-old", "2", extra=True)
        self.new_db = self.database("6.12.94-new", "2", extra=True)
        self.rom_db.write_text(self.database("6.12.94-new", "1"), encoding="utf-8")
        self.upper_db.write_text(self.old_db, encoding="utf-8")
        self.active_db.write_text(self.old_db, encoding="utf-8")
        self.rom_world.write_text("base\n", encoding="utf-8")
        self.upper_world.write_text("base\nextra\n", encoding="utf-8")
        self.active_world.write_text("base\nextra\n", encoding="utf-8")
        (self.upper / "lib/apk/packages/base.list").touch()
        (self.upper / "lib/apk/packages/extra.list").touch()
        self.backup = self.overlay / "ars2-apk-overlay-backup"

    @staticmethod
    def database(kernel, base, extra=False):
        records = [f"P:kernel\nV:{kernel}\n", f"P:base\nV:{base}\n"]
        if extra:
            records.append("P:extra\nV:1\n")
        return "\n".join(records) + "\n"

    def run_reconcile(self, fail_world_commit=False):
        env = os.environ.copy()
        env.update({
            "ARS2_ROOT": str(self.root),
            "ARS2_APK_RECONCILE_FORCE": "1",
            "ACTIVE_WORLD": str(self.active_world),
            "REAL_MV": shutil.which("mv"),
        })
        path = env["PATH"]
        with tempfile.TemporaryDirectory() as temporary:
            if fail_world_commit:
                mv = Path(temporary) / "mv"
                mv.write_text(
                    "#!/bin/sh\n"
                    "if [ \"$2\" = \"$ACTIVE_WORLD\" ]; then exit 1; fi\n"
                    "exec \"$REAL_MV\" \"$@\"\n",
                    encoding="utf-8",
                )
                mv.chmod(0o755)
                path = temporary + os.pathsep + path
            env["PATH"] = path
            return subprocess.run(
                [self.sh, str(SCRIPT)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

    def assert_converged(self):
        self.assertEqual(self.active_db.read_text(encoding="utf-8"), self.new_db)
        self.assertEqual(self.active_world.read_text(encoding="utf-8"), "base\nextra\n")

    def test_interrupted_commit_preserves_original_backup_and_converges(self):
        first = self.run_reconcile(fail_world_commit=True)
        self.assertNotEqual(first.returncode, 0)
        self.assertEqual(self.active_db.read_text(encoding="utf-8"), self.new_db)
        self.assertEqual(self.active_world.read_text(encoding="utf-8"), "base\nextra\n")
        self.assertEqual((self.backup / "installed").read_text(encoding="utf-8"), self.old_db)

        second = self.run_reconcile()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assert_converged()
        self.assertEqual((self.backup / "installed").read_text(encoding="utf-8"), self.old_db)
        self.assertEqual((self.backup / "world").read_text(encoding="utf-8"), "base\nextra\n")

    def test_repeated_reconcile_is_byte_identical_and_preserves_backup(self):
        first = self.run_reconcile()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assert_converged()
        active_db = self.active_db.read_bytes()
        active_world = self.active_world.read_bytes()
        backup_db = (self.backup / "installed").read_bytes()
        backup_world = (self.backup / "world").read_bytes()

        second = self.run_reconcile()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(self.active_db.read_bytes(), active_db)
        self.assertEqual(self.active_world.read_bytes(), active_world)
        self.assertEqual((self.backup / "installed").read_bytes(), backup_db)
        self.assertEqual((self.backup / "world").read_bytes(), backup_world)

    def test_invalid_merged_kernel_leaves_active_files_untouched(self):
        self.upper_db.write_text("", encoding="utf-8")
        active_db = self.active_db.read_bytes()
        result = self.run_reconcile()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.active_db.read_bytes(), active_db)
        self.assertFalse(self.backup.exists())


if __name__ == "__main__":
    unittest.main()
