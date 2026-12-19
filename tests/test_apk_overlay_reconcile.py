import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "istoreos-tree/target/linux/armsr/base-files/usr/sbin/ars2-apk-overlay-reconcile"


class ApkOverlayReconcileTest(unittest.TestCase):
    def write(self, root, relative, text):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def run_reconcile(self, root):
        environment = dict(
            os.environ,
            ARS2_ROOT=str(root / "root"),
            ARS2_ROM=str(root / "rom"),
            ARS2_OVERLAY=str(root / "overlay"),
            ARS2_APK_RECONCILE_FORCE="1",
        )
        return subprocess.run(["sh", str(SCRIPT)], env=environment, capture_output=True, text=True)

    def setup_reconcile_tree(self, tree):
        rom_db = """P:kernel
V:6.12.94~current-r1
A:aarch64_generic

P:base-files
V:1-r1
A:aarch64_generic

"""
        upper_db = """P:kernel
V:6.12.94~old-r1
A:aarch64_generic

P:base-files
V:1-r2
A:aarch64_generic

P:xfrpc
V:5.11.1004-r1
A:aarch64_generic

P:kmod-test
V:6.12.94~old-r1
A:aarch64_generic

"""
        self.write(tree, "rom/lib/apk/db/installed", rom_db)
        self.write(tree, "root/lib/apk/db/installed", upper_db)
        self.write(tree, "overlay/upper/lib/apk/db/installed", upper_db)
        self.write(tree, "rom/etc/apk/world", "base-files\nkernel\n")
        self.write(tree, "root/etc/apk/world", "base-files\nkernel\nxfrpc\nkmod-test\n")
        self.write(tree, "overlay/upper/etc/apk/world", "base-files\nkernel\nxfrpc\nkmod-test\n")
        self.write(tree, "overlay/upper/lib/apk/packages/xfrpc.list", "/usr/bin/xfrpc\n")
        self.write(tree, "overlay/upper/lib/apk/packages/kmod-test.list", "/lib/modules/old/kmod-test.ko\n")
        self.write(tree, "overlay/upper/lib/apk/packages/kernel.list", "/boot/kernel\n")

    def test_missing_active_database_fails_without_modifying_world_or_backup(self):
        with tempfile.TemporaryDirectory() as temporary:
            tree = Path(temporary)
            self.setup_reconcile_tree(tree)
            active_db = tree / "root/lib/apk/db/installed"
            active_db.unlink()
            world = tree / "root/etc/apk/world"
            original_world = world.read_bytes()

            result = self.run_reconcile(tree)

            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(world.read_bytes(), original_world)
            self.assertFalse((tree / "overlay/ars2-apk-overlay-backup").exists())

    def test_invalid_rom_or_kernel_metadata_fails_before_writing(self):
        cases = (
            ("rom/lib/apk/db/installed", None),
            ("rom/etc/apk/world", None),
            ("rom/lib/apk/db/installed", "P:kernel\\nA:aarch64_generic\\n\\n"),
            (
                "overlay/upper/lib/apk/db/installed",
                "P:kernel\\nA:aarch64_generic\\n\\nP:base-files\\nV:1-r2\\n\\n",
            ),
        )
        for path, replacement in cases:
            with self.subTest(path=path, replacement=replacement):
                with tempfile.TemporaryDirectory() as temporary:
                    tree = Path(temporary)
                    self.setup_reconcile_tree(tree)
                    active_db = tree / "root/lib/apk/db/installed"
                    world = tree / "root/etc/apk/world"
                    original_db = active_db.read_bytes()
                    original_world = world.read_bytes()
                    target = tree / path
                    if replacement is None:
                        target.unlink()
                    else:
                        target.write_text(replacement, encoding="utf-8")

                    result = self.run_reconcile(tree)

                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertEqual(active_db.read_bytes(), original_db)
                    self.assertEqual(world.read_bytes(), original_world)
                    self.assertFalse((tree / "overlay/ars2-apk-overlay-backup").exists())

    def test_missing_upper_database_is_a_noop(self):
        with tempfile.TemporaryDirectory() as temporary:
            tree = Path(temporary)
            self.setup_reconcile_tree(tree)
            active_db = tree / "root/lib/apk/db/installed"
            world = tree / "root/etc/apk/world"
            original_db = active_db.read_bytes()
            original_world = world.read_bytes()
            (tree / "overlay/upper/lib/apk/db/installed").unlink()

            result = self.run_reconcile(tree)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(active_db.read_bytes(), original_db)
            self.assertEqual(world.read_bytes(), original_world)
            self.assertFalse((tree / "overlay/ars2-apk-overlay-backup").exists())

    def test_preserves_userspace_package_and_drops_old_abi_kmods(self):
        with tempfile.TemporaryDirectory() as temporary:
            tree = Path(temporary)
            rom_db = """P:kernel
V:6.12.94~current-r1
A:aarch64_generic

P:base-files
V:1-r1
A:aarch64_generic

"""
            upper_db = """P:kernel
V:6.12.94~old-r1
A:aarch64_generic

P:base-files
V:1-r2
A:aarch64_generic

P:xfrpc
V:5.11.1004-r1
A:aarch64_generic

P:kmod-test
V:6.12.94~old-r1
A:aarch64_generic

"""
            active_db = upper_db
            self.write(tree, "rom/lib/apk/db/installed", rom_db)
            self.write(tree, "root/lib/apk/db/installed", active_db)
            self.write(tree, "overlay/upper/lib/apk/db/installed", upper_db)
            self.write(tree, "rom/etc/apk/world", "base-files\nkernel\n")
            self.write(tree, "root/etc/apk/world", "base-files\nkernel\nxfrpc\nkmod-test\n")
            self.write(tree, "overlay/upper/etc/apk/world", "base-files\nkernel\nxfrpc\nkmod-test\n")
            self.write(tree, "overlay/upper/lib/apk/packages/xfrpc.list", "/usr/bin/xfrpc\n")
            self.write(tree, "overlay/upper/lib/apk/packages/kmod-test.list", "/lib/modules/old/kmod-test.ko\n")
            self.write(tree, "overlay/upper/lib/apk/packages/kernel.list", "/boot/kernel\n")

            result = self.run_reconcile(tree)

            self.assertEqual(result.returncode, 0, result.stderr)
            merged_db = (tree / "root/lib/apk/db/installed").read_text(encoding="utf-8")
            merged_world = (tree / "root/etc/apk/world").read_text(encoding="utf-8").splitlines()
            dropped = (tree / "overlay/ars2-apk-overlay-backup/dropped-kmods").read_text(encoding="utf-8").splitlines()
            selected = (tree / "overlay/ars2-apk-overlay-backup/selected-packages").read_text(encoding="utf-8").splitlines()

            self.assertIn("P:kernel\nV:6.12.94~current-r1", merged_db)
            self.assertIn("P:xfrpc\nV:5.11.1004-r1", merged_db)
            self.assertNotIn("P:kmod-test", merged_db)
            self.assertIn("xfrpc", merged_world)
            self.assertNotIn("kmod-test", merged_world)
            self.assertEqual(dropped, ["kmod-test"])
            self.assertEqual(selected, ["xfrpc"])
            self.assertEqual((tree / "root/etc/ars2/apk-overlay-dropped-kmods").read_text(encoding="utf-8"), "kmod-test\n")


if __name__ == "__main__":
    unittest.main()
