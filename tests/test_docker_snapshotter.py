import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "scripts-mac/patch_ars2_docker.py"


class ARS2DockerSnapshotterTest(unittest.TestCase):
    def test_ars2_enables_existing_containerd_metadata(self):
        original = '''start_service() {
\tlocal nofile=$(cat /proc/sys/fs/nr_open)

\tprocess_config
}
'''
        original += '''\tjson_close_object

\tjson_dump > "${DOCKERD_CONF}"
'''
        with tempfile.TemporaryDirectory() as temporary:
            init = Path(temporary) / "dockerd.init"
            init.write_text(original, encoding="utf-8")
            subprocess.run([sys.executable, str(PATCH), str(init)], check=True)
            first = init.read_text(encoding="utf-8")
            self.assertIn("ars2_storage_ready() {", first)
            self.assertIn('json_add_boolean "containerd-snapshotter" 1', first)
            subprocess.run([sys.executable, str(PATCH), str(init)], check=True)
            self.assertEqual(init.read_text(encoding="utf-8"), first)
        self.assertIn('if [ "$(cat /tmp/sysinfo/board_name 2>/dev/null)" = "linkease,ars2" ]', first)
        self.assertIn('json_add_object "features"', first)
        self.assertIn('json_add_boolean "containerd-snapshotter" 1', first)
        self.assertLess(first.index('json_add_object "features"'), first.index('json_dump >'))


if __name__ == "__main__":
    unittest.main()
