import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prepare_upstream.py"


class PrepareUpstreamCacheTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        script = self.root / "scripts" / SCRIPT.name
        script.parent.mkdir()
        shutil.copy2(SCRIPT, script)
        self.script = script
        self.origin = self.root / "origin"
        subprocess.run(["git", "init", "--initial-branch=main", str(self.origin)], check=True, capture_output=True)
        (self.origin / "tracked.txt").write_text("upstream\n")
        (self.origin / ".gitignore").write_text("dl/\nbuild_dir/\nstaging_dir/\n")
        subprocess.run(["git", "-C", str(self.origin), "add", "."], check=True, capture_output=True)
        subprocess.run(
            ["git", "-C", str(self.origin), "-c", "user.name=ARS2 Test", "-c", "user.email=ars2@example.invalid", "commit", "-m", "fixture"],
            check=True,
            capture_output=True,
        )
        self.commit = subprocess.check_output(["git", "-C", str(self.origin), "rev-parse", "HEAD"], text=True).strip()
        self.feed = {
            "name": "packages",
            "repository": "https://example.invalid/packages.git",
            "commit": "0123456789abcdef0123456789abcdef01234567",
        }
        self.ars2_feed = {
            "name": "ars2",
            "repository": "https://github.com/0ct/ars2-feed.git",
            "commit": "e46690e50b498f8d9323eb8ae5b0233b318f5a07",
        }
        lock = {
            "source": {"repository": str(self.origin), "branch": "main", "commit": self.commit},
            "feeds": [self.feed, self.ars2_feed],
        }
        (self.root / "upstream.lock").write_text(json.dumps(lock))
        self.destination = self.root / "cached-tree"

    def prepare(self, check=True):
        environment = dict(os.environ, ISTOREOS=str(self.destination))
        return subprocess.run(
            [sys.executable, str(self.script)],
            cwd=self.root,
            env=environment,
            text=True,
            capture_output=True,
            check=check,
        )

    def assert_checkout_and_cache(self, sentinel):
        self.assertEqual((self.destination / "tracked.txt").read_text(encoding="utf-8"), "upstream\n")
        self.assertEqual((self.destination / sentinel).read_text(encoding="utf-8"), "preserved\n")
        head = subprocess.check_output(["git", "-C", str(self.destination), "rev-parse", "HEAD"], text=True).strip()
        self.assertEqual(head, self.commit)

    def test_download_cache_survives_checkout(self):
        (self.destination / "dl").mkdir(parents=True)
        (self.destination / "dl" / "source.tar").write_text("preserved\n")
        self.prepare()
        self.assert_checkout_and_cache("dl/source.tar")

    def test_host_and_download_caches_survive_checkout(self):
        for relative in (
            "dl/source.tar",
            "staging_dir/host/bin/tool",
            "staging_dir/hostpkg/lib/package",
            "build_dir/host/object",
            "build_dir/hostpkg/object",
        ):
            path = self.destination / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("preserved\n")
        self.prepare()
        self.assert_checkout_and_cache("staging_dir/host/bin/tool")
        self.assertEqual((self.destination / "build_dir/hostpkg/object").read_text(encoding="utf-8"), "preserved\n")

    def test_feeds_config_preserves_all_locked_remote_feeds_without_src_link(self):
        self.prepare()
        expected = (
            f"src-git {self.feed['name']} {self.feed['repository']}^{self.feed['commit']}\n"
            f"src-git {self.ars2_feed['name']} {self.ars2_feed['repository']}^{self.ars2_feed['commit']}\n"
        )
        actual = (self.destination / "feeds.conf.default").read_text(encoding="utf-8")
        self.assertEqual(actual, expected)
        self.assertNotIn("src-link", actual)

    def test_unknown_cache_content_is_rejected(self):
        (self.destination / "dl").mkdir(parents=True)
        (self.destination / "unexpected").write_text("do not merge\n")
        result = self.prepare(check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("destination exists but is not a git checkout", result.stderr)
        self.assertFalse((self.destination / ".git").exists())


if __name__ == "__main__":
    unittest.main()
