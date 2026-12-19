import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "istoreos-tree/target/linux/armsr/base-files/etc/init.d/ars2-apk-overlay"


class ApkOverlayBootTest(unittest.TestCase):
    def run_boot(self, tree, reconcile_status, repositories_status):
        binaries = tree / "usr/sbin"
        binaries.mkdir(parents=True)
        reconcile = binaries / "ars2-apk-overlay-reconcile"
        reconcile.write_text(
            f"#!/bin/sh\nprintf 'reconcile output\\n'\nexit {reconcile_status}\n",
            encoding="utf-8",
        )
        repositories = binaries / "ars2-apk-repositories"
        repositories.write_text(
            "#!/bin/sh\nprintf 'repositories ran\\n' > \"$TEST_REPOSITORIES_MARKER\"\n"
            f"printf 'repositories output\\n'\nexit {repositories_status}\n",
            encoding="utf-8",
        )
        reconcile.chmod(0o755)
        repositories.chmod(0o755)

        init_script = tree / "ars2-apk-overlay"
        init_script.write_text(
            SCRIPT.read_text(encoding="utf-8")
            .replace("/usr/sbin/ars2-apk-overlay-reconcile", str(reconcile))
            .replace("/usr/sbin/ars2-apk-repositories", str(repositories)),
            encoding="utf-8",
        )
        log = tree / "logger.log"
        logger = tree / "logger"
        logger.write_text(
            "#!/bin/sh\ncat >> \"$TEST_LOG\"\nexit 0\n",
            encoding="utf-8",
        )
        logger.chmod(0o755)
        environment = dict(
            os.environ,
            PATH=f"{tree}{os.pathsep}{os.environ['PATH']}",
            TEST_LOG=str(log),
            TEST_REPOSITORIES_MARKER=str(tree / "repositories-ran"),
        )
        result = subprocess.run(
            ["sh", "-c", f'. "{init_script}"; boot'],
            env=environment,
            capture_output=True,
            text=True,
        )
        return result, tree, log

    def test_reconcile_failure_is_logged_and_returned_after_repository_sync(self):
        with tempfile.TemporaryDirectory() as temporary:
            result, tree, log = self.run_boot(Path(temporary), 7, 0)

            self.assertEqual(result.returncode, 7, result.stderr)
            self.assertTrue((tree / "repositories-ran").is_file())
            self.assertEqual(
                log.read_text(encoding="utf-8"),
                "reconcile output\nrepositories output\n",
            )

    def test_repository_failure_is_returned_when_reconcile_succeeds(self):
        with tempfile.TemporaryDirectory() as temporary:
            result, tree, log = self.run_boot(Path(temporary), 0, 9)

            self.assertEqual(result.returncode, 9, result.stderr)
            self.assertTrue((tree / "repositories-ran").is_file())
            self.assertEqual(
                log.read_text(encoding="utf-8"),
                "reconcile output\nrepositories output\n",
            )


if __name__ == "__main__":
    unittest.main()
