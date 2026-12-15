import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/sync_components.py"
LZO_MAKEFILE = """PKG_NAME:=lzo
PKG_VERSION:=2.10
PKG_RELEASE:=4

CMAKE_OPTIONS += \\
\t-DENABLE_SHARED=ON \\
\t-DENABLE_STATIC=ON \\
\t-DBUILD_TESTING=OFF
"""


class SyncPreflightTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "root"
        self.base = Path(self.temporary.name) / "base"
        self.candidate = Path(self.temporary.name) / "candidate"
        self.root.mkdir()

    def configure(self, components):
        for component in components:
            if component["strategy"] == "strict-patch":
                component.setdefault("lifecycle", {
                    "reason": "Exercise strict-patch preflight.",
                    "verify": "tests/test_lifecycle.py",
                    "remove_when": "The upstream behavior is equivalent.",
                    "upstream_pr": None,
                })
        manifest = {"schema": 1, "components": components}
        (self.root / "components.json").write_text(json.dumps(manifest), encoding="utf-8")
        if any(component["strategy"] == "strict-patch" for component in components):
            (self.root / "tests").mkdir(exist_ok=True)
            (self.root / "tests/test_lifecycle.py").write_text("test\n", encoding="utf-8")
        lock = {
            "feeds": [{
                "name": "ars2",
                "repository": "https://github.com/0ct/ars2-feed.git",
                "commit": "e46690e50b498f8d9323eb8ae5b0233b318f5a07",
            }],
        }
        (self.root / "upstream.lock").write_text(json.dumps(lock), encoding="utf-8")
        for component in components:
            if component["strategy"] == "feed":
                continue
            local = self.root / component["local"]
            local.parent.mkdir(parents=True, exist_ok=True)
            if component["local"] == "scripts-mac/patch_cmake4.py":
                shutil.copy2(ROOT / component["local"], local)
            else:
                local.write_text("local\n", encoding="utf-8")

    def make_repository(self, path, feed=False):
        path.mkdir(parents=True, exist_ok=True)
        self.git(path, "init", "-q")
        if feed:
            (path / ".gitignore").write_text("feeds/\n", encoding="utf-8")
            self.git(path, "add", ".gitignore")
        self.git(path, "-c", "user.name=ARS2 Test", "-c", "user.email=ars2@example.invalid", "commit", "--allow-empty", "-q", "-m", "main tree")
        if feed:
            feed_path = path / "feeds/packages"
            feed_path.mkdir(parents=True)
            self.git(feed_path, "init", "-q")
            self.git(feed_path, "-c", "user.name=ARS2 Test", "-c", "user.email=ars2@example.invalid", "commit", "--allow-empty", "-q", "-m", "packages feed")

    def commit_all(self, path):
        self.git(path, "add", "-A")
        self.git(path, "-c", "user.name=ARS2 Test", "-c", "user.email=ars2@example.invalid", "commit", "--allow-empty", "-q", "-m", "test input")

    def commit_tree(self, tree, feed=False):
        if feed:
            self.commit_all(tree / "feeds/packages")
        self.commit_all(tree)

    def git(self, path, *arguments):
        return subprocess.run(
            ["git", "-C", str(path), *arguments],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def write_upstream(self, tree, relative, content):
        path = tree / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        return path

    def run_preflight(self, output=None, base=None, candidate=None):
        command = [
            sys.executable,
            str(SCRIPT),
            "--preflight",
            "--root",
            str(self.root),
            "--base-tree",
            str(base or self.base),
            "--candidate-tree",
            str(candidate or self.candidate),
        ]
        if output:
            command.extend(["--output", str(output)])
        return subprocess.run(command, capture_output=True)

    def test_identical_trees_pass_without_changed_files(self):
        component = {
            "id": "documentation",
            "strategy": "overlay",
            "local": "local.txt",
            "upstream": "target/documentation",
        }
        self.configure([component])
        for tree in (self.base, self.candidate):
            self.make_repository(tree)
            self.write_upstream(tree, component["upstream"] + "/readme.txt", "same\n")
            self.commit_tree(tree)
        result = self.run_preflight()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["changed_files"], [])
        self.assertFalse(report["component_results"][0]["changed"])
        self.assertEqual(report["checks"], [])

    def test_local_provenance_supports_non_git_and_tracks_real_repository_state(self):
        component = {
            "id": "documentation",
            "strategy": "overlay",
            "local": "local.txt",
            "upstream": "target/documentation",
        }
        self.configure([component])
        for tree in (self.base, self.candidate):
            self.make_repository(tree)
            self.write_upstream(tree, component["upstream"] + "/readme.txt", "same\n")
            self.commit_tree(tree)
        manifest_sha256 = hashlib.sha256((self.root / "components.json").read_bytes()).hexdigest()

        non_git = self.run_preflight()
        self.assertEqual(non_git.returncode, 0, non_git.stderr + non_git.stdout)
        non_git_report = json.loads(non_git.stdout)
        self.assertEqual(
            non_git_report["ars2"],
            {"commit": None, "dirty": None, "manifest_sha256": manifest_sha256},
        )
        clean_local_sha256 = non_git_report["component_results"][0]["local_sha256"]
        self.assertIsNotNone(clean_local_sha256)

        self.make_repository(self.root)
        self.commit_all(self.root)
        root_commit = self.git(self.root, "rev-parse", "HEAD")
        clean = self.run_preflight()
        self.assertEqual(clean.returncode, 0, clean.stderr + clean.stdout)
        clean_report = json.loads(clean.stdout)
        self.assertEqual(
            clean_report["ars2"],
            {"commit": root_commit, "dirty": False, "manifest_sha256": manifest_sha256},
        )

        (self.root / "local.txt").write_text("uncommitted\n", encoding="utf-8")
        dirty = self.run_preflight()
        repeated = self.run_preflight()
        self.assertEqual(dirty.returncode, 0, dirty.stderr + dirty.stdout)
        self.assertEqual(repeated.returncode, 0, repeated.stderr + repeated.stdout)
        self.assertEqual(dirty.stdout, repeated.stdout)
        dirty_report = json.loads(dirty.stdout)
        self.assertEqual(
            dirty_report["ars2"],
            {"commit": root_commit, "dirty": True, "manifest_sha256": manifest_sha256},
        )
        self.assertNotEqual(dirty_report["component_results"][0]["local_sha256"], clean_local_sha256)

    def test_unstaged_local_executable_change_updates_dirty_state_and_hash(self):
        component = {
            "id": "documentation",
            "strategy": "overlay",
            "local": "local.txt",
            "upstream": "target/documentation",
        }
        self.configure([component])
        local = self.root / component["local"]
        local.chmod(local.stat().st_mode & ~0o111)
        plain_mode = local.stat().st_mode
        if plain_mode & 0o111:
            self.skipTest("filesystem stat does not support non-executable files")
        for tree in (self.base, self.candidate):
            self.make_repository(tree)
            self.write_upstream(tree, component["upstream"] + "/readme.txt", "same\n")
            self.commit_tree(tree)
        self.make_repository(self.root)
        self.commit_all(self.root)

        clean = self.run_preflight()
        self.assertEqual(clean.returncode, 0, clean.stderr + clean.stdout)
        clean_report = json.loads(clean.stdout)
        self.assertFalse(clean_report["ars2"]["dirty"])
        clean_sha256 = clean_report["component_results"][0]["local_sha256"]

        try:
            local.chmod(plain_mode | 0o111)
            if not local.stat().st_mode & 0o111:
                self.skipTest("filesystem stat does not support executable mode changes")
            dirty = self.run_preflight()
            self.assertEqual(dirty.returncode, 0, dirty.stderr + dirty.stdout)
            dirty_report = json.loads(dirty.stdout)
            self.assertTrue(dirty_report["ars2"]["dirty"])
            self.assertNotEqual(dirty_report["component_results"][0]["local_sha256"], clean_sha256)
        finally:
            local.chmod(plain_mode)

        restored = self.run_preflight()
        self.assertEqual(restored.returncode, 0, restored.stderr + restored.stdout)
        restored_report = json.loads(restored.stdout)
        self.assertFalse(restored_report["ars2"]["dirty"])
        self.assertEqual(restored_report["component_results"][0]["local_sha256"], clean_sha256)

    def test_optional_upstream_missing_in_both_trees_is_unchanged(self):
        component = {
            "id": "optional",
            "strategy": "overlay",
            "local": "local.txt",
            "upstream": "target/optional",
            "allow_upstream_missing": True,
        }
        self.configure([component])
        for tree in (self.base, self.candidate):
            self.make_repository(tree)

        result = self.run_preflight()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["changed_files"], [])
        self.assertFalse(report["component_results"][0]["changed"])

    def test_committed_executable_only_change_is_modified_and_changes_hashes(self):
        component = {
            "id": "documentation",
            "strategy": "overlay",
            "local": "local.txt",
            "upstream": "target/documentation",
        }
        self.configure([component])
        for tree in (self.base, self.candidate):
            self.make_repository(tree)
            self.write_upstream(tree, component["upstream"] + "/readme.txt", "same\n")
            self.commit_tree(tree)
        candidate_file = self.candidate / component["upstream"] / "readme.txt"
        candidate_file.chmod(candidate_file.stat().st_mode | 0o111)
        self.git(self.candidate, "update-index", "--chmod=+x", component["upstream"] + "/readme.txt")
        self.git(
            self.candidate,
            "-c",
            "user.name=ARS2 Test",
            "-c",
            "user.email=ars2@example.invalid",
            "commit",
            "-q",
            "-m",
            "executable mode only",
        )
        raw_change = self.git(self.candidate, "diff-tree", "--no-commit-id", "--raw", "-r", "HEAD")
        self.assertIn(":100644 100755", raw_change)

        result = self.run_preflight()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(
            report["changed_files"],
            [{
                "path": "target/documentation/readme.txt",
                "change": "modified",
                "component_ids": ["documentation"],
            }],
        )
        component_result = report["component_results"][0]
        self.assertTrue(component_result["changed"])
        self.assertNotEqual(component_result["base_sha256"], component_result["candidate_sha256"])

    def test_directory_symlink_targets_are_included_in_preflight_hashes(self):
        component = {
            "id": "documentation",
            "strategy": "overlay",
            "local": "local.txt",
            "upstream": "target/documentation",
        }
        self.configure([component])
        for tree in (self.base, self.candidate):
            self.make_repository(tree)
            for name in ("one", "two"):
                (tree / component["upstream"] / name).mkdir(parents=True)
            link = tree / component["upstream"] / "linked"
            try:
                link.symlink_to("one" if tree == self.base else "two", target_is_directory=True)
            except OSError as error:
                self.skipTest(f"directory symlinks are unavailable: {error}")
            self.commit_tree(tree)

        result = self.run_preflight()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        component_result = json.loads(result.stdout)["component_results"][0]
        self.assertNotEqual(component_result["base_sha256"], component_result["candidate_sha256"])

    def test_added_deleted_modified_and_type_changes_map_to_all_strategies(self):
        components = [
            {
                "id": "overlay",
                "strategy": "overlay",
                "local": "overlay.txt",
                "upstream": "target/shared",
            },
            {
                "id": "exclusion",
                "strategy": "exclusion",
                "local": "exclusion.txt",
                "upstream": "target/shared",
            },
        ]
        self.configure(components)
        self.make_repository(self.base)
        self.make_repository(self.candidate)
        for tree in (self.base, self.candidate):
            self.write_upstream(tree, "target/shared/modified.txt", "before\n" if tree == self.base else "after\n")
        self.write_upstream(self.base, "target/shared/deleted.txt", "deleted\n")
        self.write_upstream(self.candidate, "target/shared/added.txt", "added\n")
        self.write_upstream(self.base, "target/shared/switched", "file\n")
        self.write_upstream(self.candidate, "target/shared/switched/child.txt", "directory\n")
        self.commit_tree(self.base)
        self.commit_tree(self.candidate)

        result = self.run_preflight()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(
            [(item["path"], item["change"], item["component_ids"]) for item in report["changed_files"]],
            [
                ("target/shared/added.txt", "added", ["exclusion", "overlay"]),
                ("target/shared/deleted.txt", "deleted", ["exclusion", "overlay"]),
                ("target/shared/modified.txt", "modified", ["exclusion", "overlay"]),
                ("target/shared/switched", "type_changed", ["exclusion", "overlay"]),
            ],
        )
        self.assertTrue(all(component["changed"] for component in report["component_results"]))
        self.assertTrue(all(component["status"] == "PASS" for component in report["component_results"]))

    def test_missing_required_upstream_and_local_source_fail(self):
        components = [
            {
                "id": "required",
                "strategy": "overlay",
                "local": "present.txt",
                "upstream": "target/required",
            },
            {
                "id": "missing-local",
                "strategy": "exclusion",
                "local": "absent.txt",
                "upstream": "target/optional",
                "allow_upstream_missing": True,
            },
        ]
        self.configure(components[:1])
        manifest = json.loads((self.root / "components.json").read_text(encoding="utf-8"))
        manifest["components"].append(components[1])
        (self.root / "components.json").write_text(json.dumps(manifest), encoding="utf-8")
        for tree in (self.base, self.candidate):
            self.make_repository(tree)
        self.write_upstream(self.base, "target/required/file.txt", "before\n")
        self.commit_tree(self.base)

        result = self.run_preflight()
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(
            {failure["code"] for failure in report["failures"]},
            {"missing_required_upstream", "missing_local_source"},
        )

    def test_dirty_declared_paths_return_provenance_error(self):
        components = [
            {
                "id": "documentation",
                "strategy": "overlay",
                "local": "local.txt",
                "upstream": "target/documentation",
            },
            {
                "id": "feed",
                "strategy": "overlay",
                "local": "feed.txt",
                "upstream": "feeds/packages/libs/lzo",
            },
        ]
        self.configure(components)
        for tree in (self.base, self.candidate):
            self.make_repository(tree, feed=True)
            self.write_upstream(tree, "target/documentation/readme.txt", "same\n")
            self.write_upstream(tree, "feeds/packages/libs/lzo/Makefile", "same\n")
            self.commit_tree(tree, feed=True)

        for tree_name in ("base", "candidate"):
            tree = getattr(self, tree_name)
            for repository, relative in (
                ("main", "target/documentation"),
                ("feed", "feeds/packages/libs/lzo"),
            ):
                tracked = tree / relative / ("readme.txt" if repository == "main" else "Makefile")
                original = tracked.read_bytes()
                for modification in ("tracked", "untracked"):
                    with self.subTest(tree=tree_name, repository=repository, modification=modification):
                        if modification == "tracked":
                            tracked.write_bytes(b"dirty\n")
                        else:
                            untracked = tree / relative / "untracked.txt"
                            untracked.write_text("dirty\n", encoding="utf-8")
                        result = self.run_preflight()
                        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
                        report = json.loads(result.stdout)
                        self.assertEqual(report["status"], "ERROR")
                        self.assertEqual([failure["code"] for failure in report["failures"]], ["provenance_error"])
                        if modification == "tracked":
                            tracked.write_bytes(original)
                        else:
                            untracked.unlink()

    def test_dirty_undeclared_paths_do_not_affect_preflight(self):
        components = [
            {
                "id": "documentation",
                "strategy": "overlay",
                "local": "local.txt",
                "upstream": "target/documentation",
            },
            {
                "id": "feed",
                "strategy": "overlay",
                "local": "feed.txt",
                "upstream": "feeds/packages/libs/lzo",
            },
        ]
        self.configure(components)
        for tree in (self.base, self.candidate):
            self.make_repository(tree, feed=True)
            for relative in (
                "target/documentation/readme.txt",
                "feeds/packages/libs/lzo/Makefile",
                "outside.txt",
                "feeds/packages/outside.txt",
            ):
                self.write_upstream(tree, relative, "same\n")
            self.commit_tree(tree, feed=True)
        for tree in (self.base, self.candidate):
            self.write_upstream(tree, "outside.txt", "dirty\n")
            self.write_upstream(tree, "untracked.txt", "dirty\n")
            self.write_upstream(tree, "feeds/packages/outside.txt", "dirty\n")
            self.write_upstream(tree, "feeds/packages/untracked.txt", "dirty\n")

        result = self.run_preflight()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["changed_files"], [])

    def test_preflight_does_not_refresh_input_git_indexes(self):
        component = {
            "id": "documentation",
            "strategy": "overlay",
            "local": "local.txt",
            "upstream": "target/documentation",
        }
        self.configure([component])
        tracked = {}
        for tree in (self.base, self.candidate):
            self.make_repository(tree)
            tracked[tree] = self.write_upstream(tree, component["upstream"] + "/readme.txt", "same\n")
            self.commit_tree(tree)
            tracked[tree].touch()
        indexes = {tree: (tree / ".git/index").read_bytes() for tree in (self.base, self.candidate)}

        result = self.run_preflight()

        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        for tree, before in indexes.items():
            with self.subTest(tree=tree.name):
                self.assertEqual((tree / ".git/index").read_bytes(), before)

    def test_real_lzo_patch_passes_and_rejects_incompatible_content_without_candidate_writes(self):
        component = {
            "id": "lzo-cmake4",
            "strategy": "strict-patch",
            "local": "scripts-mac/patch_cmake4.py",
            "upstream": "feeds/packages/libs/lzo",
            "patch_args": ["Makefile"],
        }
        self.configure([component])
        for tree in (self.base, self.candidate):
            self.make_repository(tree, feed=True)
        upstream = component["upstream"] + "/Makefile"
        self.write_upstream(self.base, upstream, LZO_MAKEFILE)
        candidate_makefile = self.write_upstream(self.candidate, upstream, LZO_MAKEFILE)
        self.commit_tree(self.base, feed=True)
        self.commit_tree(self.candidate, feed=True)

        compatible = self.run_preflight()
        self.assertEqual(compatible.returncode, 0, compatible.stderr + compatible.stdout)
        report = json.loads(compatible.stdout)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["checks"], [{"kind": "strict_patch", "component_id": "lzo-cmake4", "status": "PASS", "exit_code": 0}])
        self.assertEqual(candidate_makefile.read_text(encoding="utf-8"), LZO_MAKEFILE)
        feed_head = self.git(self.candidate / "feeds/packages", "rev-parse", "HEAD")
        main_head = self.git(self.candidate, "rev-parse", "HEAD")
        self.assertEqual(report["candidate_commit"]["feeds"]["packages"], feed_head)
        self.assertEqual(report["candidate_commit"]["source"], main_head)
        self.assertNotEqual(feed_head, main_head)

        incompatible_bytes = LZO_MAKEFILE.replace("PKG_VERSION:=2.10", "PKG_VERSION:=2.11").encode("utf-8")
        candidate_makefile.write_bytes(incompatible_bytes)
        self.commit_all(self.candidate / "feeds/packages")
        incompatible = self.run_preflight()
        self.assertEqual(incompatible.returncode, 1, incompatible.stderr)
        report = json.loads(incompatible.stdout)
        self.assertEqual(report["failures"][0]["code"], "strict_patch_rejected")
        self.assertEqual(report["checks"][0]["status"], "FAIL")
        self.assertEqual(
            report["failures"][0]["message"],
            "CMake 4 compatibility patch did not apply to lzo at feeds/packages/libs/lzo/Makefile",
        )
        self.assertNotIn(str(Path(self.temporary.name)), report["failures"][0]["message"])
        self.assertNotIn("ars2-preflight-", report["failures"][0]["message"])
        self.assertEqual(candidate_makefile.read_bytes(), incompatible_bytes)

    def test_dirty_strict_patch_candidate_returns_provenance_error(self):
        component = {
            "id": "lzo-cmake4",
            "strategy": "strict-patch",
            "local": "scripts-mac/patch_cmake4.py",
            "upstream": "feeds/packages/libs/lzo",
            "patch_args": ["Makefile"],
        }
        self.configure([component])
        for tree in (self.base, self.candidate):
            self.make_repository(tree, feed=True)
            self.write_upstream(tree, component["upstream"] + "/Makefile", LZO_MAKEFILE)
            self.commit_tree(tree, feed=True)
        candidate_makefile = self.candidate / component["upstream"] / "Makefile"
        incompatible_bytes = LZO_MAKEFILE.replace("PKG_VERSION:=2.10", "PKG_VERSION:=2.11").encode("utf-8")
        candidate_makefile.write_bytes(incompatible_bytes)

        result = self.run_preflight()
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "ERROR")
        self.assertEqual([failure["code"] for failure in report["failures"]], ["provenance_error"])
        self.assertEqual(report["checks"], [])
        self.assertEqual(candidate_makefile.read_bytes(), incompatible_bytes)

    def test_output_is_deterministic_and_matches_output_file(self):
        component = {
            "id": "lzo-cmake4",
            "strategy": "strict-patch",
            "local": "scripts-mac/patch_cmake4.py",
            "upstream": "feeds/packages/libs/lzo",
            "patch_args": ["Makefile"],
        }
        self.configure([component])
        for tree in (self.base, self.candidate):
            self.make_repository(tree, feed=True)
            self.write_upstream(tree, component["upstream"] + "/Makefile", "incompatible\n")
            self.commit_tree(tree, feed=True)
        first_output = Path(self.temporary.name) / "first.json"
        second_output = Path(self.temporary.name) / "second.json"
        first = self.run_preflight(first_output)
        second = self.run_preflight(second_output)
        self.assertEqual(first.returncode, 1, first.stderr)
        self.assertEqual(second.returncode, 1, second.stderr)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(first.stdout, first_output.read_bytes())
        self.assertEqual(second.stdout, second_output.read_bytes())
        self.assertNotIn(b"ars2-preflight-", first.stdout)

    def test_output_write_oserror_is_structured_and_does_not_traceback(self):
        component = {
            "id": "documentation",
            "strategy": "overlay",
            "local": "local.txt",
            "upstream": "target/documentation",
        }
        self.configure([component])
        self.make_repository(self.base)
        self.make_repository(self.candidate)
        output = Path(self.temporary.name) / "existing-directory"
        output.mkdir()

        result = self.run_preflight(output)

        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        self.assertEqual(result.stderr, b"")
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "ERROR")
        self.assertEqual([failure["code"] for failure in report["failures"]], ["output_error"])
        self.assertNotIn("Traceback", result.stdout.decode("utf-8"))
        self.assertNotIn("ars2-preflight-", result.stdout.decode("utf-8"))

    def test_output_cannot_modify_an_input_tree(self):
        component = {
            "id": "documentation",
            "strategy": "overlay",
            "local": "local.txt",
            "upstream": "target/documentation",
        }
        self.configure([component])
        self.make_repository(self.base)
        self.make_repository(self.candidate)
        output = self.candidate / "preflight.json"
        result = self.run_preflight(output)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "ERROR")
        self.assertFalse(output.exists())

    def test_output_cannot_modify_local_ars2_inputs(self):
        component = {
            "id": "documentation",
            "strategy": "overlay",
            "local": "local.txt",
            "upstream": "target/documentation",
        }
        self.configure([component])
        for tree in (self.base, self.candidate):
            self.make_repository(tree)
            self.write_upstream(tree, component["upstream"] + "/readme.txt", "same\n")
            self.commit_tree(tree)
        manifest = self.root / "components.json"
        original = manifest.read_bytes()

        result = self.run_preflight(manifest)

        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "ERROR")
        self.assertEqual([failure["code"] for failure in report["failures"]], ["input_error"])
        self.assertEqual(manifest.read_bytes(), original)

    def test_patch_args_cannot_escape_upstream_root(self):
        component = {
            "id": "lzo-cmake4",
            "strategy": "strict-patch",
            "local": "scripts-mac/patch_cmake4.py",
            "upstream": "feeds/packages/libs/lzo",
            "patch_args": ["../Makefile"],
        }
        self.configure([component])
        self.base.mkdir()
        self.candidate.mkdir()
        result = self.run_preflight()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "ERROR")

    def test_feed_changes_are_reviewed_without_running_a_strict_patch(self):
        component = {
            "id": "remote-feed",
            "strategy": "feed",
            "feed": "ars2",
            "package": "luci-app-ars2-xfrpc",
            "upstream": "feeds/packages/net/xfrpc",
        }
        self.configure([component])
        for tree in (self.base, self.candidate):
            self.make_repository(tree, feed=True)
            self.write_upstream(
                tree,
                component["upstream"] + "/Makefile",
                "before\n" if tree == self.base else "after\n",
            )
            self.commit_tree(tree, feed=True)

        result = self.run_preflight()

        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["checks"], [])
        self.assertTrue(report["component_results"][0]["changed"])
        self.assertEqual(report["component_results"][0]["strategy"], "feed")
        self.assertIsNone(report["component_results"][0]["local_sha256"])
        self.assertEqual(
            report["component_results"][0]["feed_commit"],
            "e46690e50b498f8d9323eb8ae5b0233b318f5a07",
        )
        self.assertEqual(
            report["changed_files"],
            [{
                "path": "feeds/packages/net/xfrpc/Makefile",
                "change": "modified",
                "component_ids": ["remote-feed"],
            }],
        )

    def test_feed_without_locked_commit_fails_without_local_source(self):
        component = {
            "id": "remote-feed",
            "strategy": "feed",
            "feed": "ars2",
            "package": "luci-app-ars2-xfrpc",
            "upstream": "feeds/packages/net/xfrpc",
        }
        self.configure([component])
        (self.root / "upstream.lock").write_text(json.dumps({"feeds": []}), encoding="utf-8")
        for tree in (self.base, self.candidate):
            self.make_repository(tree, feed=True)
            self.write_upstream(tree, component["upstream"] + "/Makefile", "same\n")
            self.commit_tree(tree, feed=True)

        result = self.run_preflight()

        self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual([failure["code"] for failure in report["failures"]], ["missing_feed_lock"])
        self.assertEqual(report["checks"], [])
        self.assertIsNone(report["component_results"][0]["local_sha256"])
        self.assertEqual(report["component_results"][0]["status"], "FAIL")

    def test_all_fourteen_strict_patches_declare_safe_arguments(self):
        components = json.loads((ROOT / "components.json").read_text(encoding="utf-8"))["components"]
        strict = [component for component in components if component["strategy"] == "strict-patch"]
        self.assertEqual(len(strict), 14)
        for component in strict:
            with self.subTest(component=component["id"]):
                self.assertTrue(component["patch_args"])
                for argument in component["patch_args"]:
                    path = Path(argument)
                    self.assertFalse(path.is_absolute())
                    self.assertNotIn("..", path.parts)


if __name__ == "__main__":
    unittest.main()
