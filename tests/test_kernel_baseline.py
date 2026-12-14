import hashlib
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ARS2KernelBaselineTest(unittest.TestCase):
    def test_known_good_sata_kernel_is_pinned_with_upstream_hash(self):
        version = (ROOT / "istoreos-tree/target/linux/generic/kernel-6.12").read_text(encoding="utf-8")
        self.assertEqual(
            version.splitlines(),
            [
                "LINUX_VERSION-6.12 = .94",
                "LINUX_KERNEL_HASH-6.12.94 = e998a232b9418db3301cb58468e291a4f41d6ab8306029b30d991f56251dc8d2",
            ],
        )
        upstream = json.loads((ROOT / "upstream.lock").read_text(encoding="utf-8"))
        self.assertEqual(upstream["source"]["commit"], "d981564d7e2fd77612a948f983dc4815c374f888")

    def test_generic_patchset_matches_the_known_good_kernel(self):
        apply_script = (ROOT / "scripts/apply_ars2.sh").read_text(encoding="utf-8")
        baseline = "d3e9c963ef8943602c8bade202af62185d0e16d5"
        self.assertIn("rm -rf target/linux/generic target/linux/armsr", apply_script)
        self.assertIn(f"git archive {baseline} target/linux/generic target/linux/armsr | tar -x", apply_script)
        archive = apply_script.index(f"git archive {baseline}")
        overlay = apply_script.index('cp -Rp "$ROOT/istoreos-tree/." .')
        self.assertLess(archive, overlay)
        watchdog = ROOT / "istoreos-tree/target/linux/armsr/patches-6.12/307-watchdog-rtd119x-restart.patch"
        self.assertEqual(hashlib.sha256(watchdog.read_bytes()).hexdigest(), "dda0f2622d29b56432788e94a45a78ce09bb4291b82c0ac347315485a2fca048")


if __name__ == "__main__":
    unittest.main()
