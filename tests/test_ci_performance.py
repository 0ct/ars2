import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILD_WORKFLOW = ROOT / ".github/workflows/build.yml"


def load_module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FINGERPRINT = load_module("ci_firmware_fingerprint")
VALIDATE = load_module("ci_validate_image")
NORMALIZE = load_module("ci_normalize_source_times")
PREPARE_GO = load_module("prepare_go")


class FirmwareFingerprintTest(unittest.TestCase):
    def test_content_mode_and_signing_identity_change_digest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "port/driver.c"
            source.parent.mkdir()
            source.write_text("int main(void) { return 0; }\n", encoding="utf-8")
            entries = [("port/driver.c", "100644")]
            baseline = FINGERPRINT.fingerprint_files(root, entries, "persistent")
            self.assertEqual(baseline, FINGERPRINT.fingerprint_files(root, entries, "persistent"))
            self.assertNotEqual(
                baseline, FINGERPRINT.fingerprint_files(root, entries, "ephemeral")
            )
            self.assertNotEqual(
                baseline,
                FINGERPRINT.fingerprint_files(root, entries, "persistent", profile="proxy-bundles"),
            )
            with self.assertRaises(ValueError):
                FINGERPRINT.fingerprint_files(root, entries, "persistent", profile="custom")
            self.assertNotEqual(
                baseline,
                FINGERPRINT.fingerprint_files(root, entries, "persistent", "Linux|X64|new-image"),
            )
            self.assertNotEqual(
                baseline,
                FINGERPRINT.fingerprint_files(root, [("port/driver.c", "100755")], "persistent"),
            )
            source.write_text("int main(void) { return 1; }\n", encoding="utf-8")
            self.assertNotEqual(baseline, FINGERPRINT.fingerprint_files(root, entries, "persistent"))

    def test_non_firmware_files_are_excluded(self):
        for path in (
            "README.md",
            "scripts/README.md",
            "tests/test_ci_performance.py",
            "tools/ars2-cli/src/main.rs",
            "scripts-windows/ars2_stability.py",
            ".github/workflows/upstream.yml",
        ):
            with self.subTest(path=path):
                self.assertFalse(FINGERPRINT.is_firmware_input(path))
        for path in (
            "upstream.lock",
            "rtd1296-ars2.dts",
            "port/clk-ars2-scpu.c",
            "scripts/apply_ars2.sh",
            ".github/workflows/build.yml",
        ):
            with self.subTest(path=path):
                self.assertTrue(FINGERPRINT.is_firmware_input(path))


class ValidationContextTest(unittest.TestCase):
    def test_context_detects_corruption_and_extra_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = Path(temporary) / "context"
            context.mkdir()
            (context / "tool").write_bytes(b"verified tool")
            VALIDATE.write_context_manifest(context)
            VALIDATE.verify_context(context)
            (context / "tool").write_bytes(b"corrupted")
            with self.assertRaises(SystemExit):
                VALIDATE.verify_context(context)

    def test_context_rejects_unsafe_or_incomplete_manifest_entries(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = Path(temporary) / "context"
            context.mkdir()
            manifest = context / "manifest.json"

            for entry in (
                {"../escape": "0" * 64},
                {"missing": "0" * 64},
                {"tool": "not-a-sha256"},
            ):
                with self.subTest(entry=entry):
                    manifest.write_text(
                        json.dumps({"schema": 1, "files": entry}),
                        encoding="utf-8",
                    )
                    with self.assertRaises(SystemExit):
                        VALIDATE.verify_context(context)

            manifest.write_text(json.dumps({"schema": 2, "files": {}}), encoding="utf-8")
            with self.assertRaises(SystemExit):
                VALIDATE.verify_context(context)

    def test_context_manifest_includes_nested_manifests(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = Path(temporary) / "context"
            nested = context / "quickstart"
            nested.mkdir(parents=True)
            (nested / "manifest.json").write_text("{}", encoding="utf-8")
            VALIDATE.write_context_manifest(context)
            manifest = json.loads((context / "manifest.json").read_text(encoding="utf-8"))
            self.assertIn("quickstart/manifest.json", manifest["files"])
            VALIDATE.verify_context(context)
            (context / "unexpected").write_bytes(b"extra")
            with self.assertRaises(SystemExit):
                VALIDATE.verify_context(context)

    def test_context_includes_usign_required_by_fwtool(self):
        text = (ROOT / "scripts/ci_validate_image.py").read_text(encoding="utf-8")
        self.assertIn('for name in ("fwtool", "ucert", "usign"):', text)


class RootfsListingTest(unittest.TestCase):
    def test_unsquashfs_prefix_is_normalized_without_weakening_checks(self):
        paths = VALIDATE.rootfs_paths(
            "squashfs-root\n"
            "squashfs-root/usr/bin/dockerd\n"
            "squashfs-root/lib/modules/6.12.94/exfat.ko\n"
        )
        self.assertIn("/", paths)
        self.assertIn("/usr/bin/dockerd", paths)
        self.assertIn("/lib/modules/6.12.94/exfat.ko", paths)
        self.assertNotIn("/usr/bin/containerd-stress", paths)
        with self.assertRaises(SystemExit):
            VALIDATE.rootfs_paths("relative/path\n")


class SourceTimestampTest(unittest.TestCase):
    def test_source_times_are_stable_without_touching_build_outputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "package/example/Makefile"
            output = root / "build_dir/host/tool/.built"
            nested = root / "package/example/bin/tool"
            nested.parent.mkdir(parents=True)
            output.parent.mkdir(parents=True)
            source.write_text("all:\n", encoding="utf-8")
            nested.write_bytes(b"source")
            output.write_bytes(b"built")
            os.utime(output, (200, 200))
            self.assertEqual(NORMALIZE.normalize_tree(root, 1700000000), 2)
            self.assertEqual(source.stat().st_mtime, 1700000000)
            self.assertEqual(nested.stat().st_mtime, 1700000000)
            self.assertEqual(output.stat().st_mtime, 200)
            self.assertEqual(NORMALIZE.normalize_tree(root, 1700000000), 2)
            self.assertEqual(source.stat().st_mtime, 1700000000)


class PerformanceWorkflowTest(unittest.TestCase):
    def test_cached_firmware_is_revalidated_and_release_waits_for_all_checks(self):
        text = BUILD_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("ars2-firmware-v2-${{ steps.firmware_inputs.outputs.sha256 }}", text)
        self.assertIn("ARS2_BUILD_PROFILE: pure", text)
        self.assertIn("python3 scripts/ci_validate_image.py --pack", text)
        self.assertIn("id: cached_validation", text)
        self.assertIn("continue-on-error: true", text)
        self.assertIn("python3 scripts/ci_cache_decision.py", text)
        cache_decision = (ROOT / "scripts/ci_cache_decision.py").read_text(encoding="utf-8")
        self.assertIn("validation != \"success\"", cache_decision)
        self.assertIn("rebuilding all firmware inputs", cache_decision)
        self.assertIn("Test QuickStart backend from validated cache", text)
        self.assertIn("needs: [static, cli, build]", text)
        validator = (ROOT / "scripts/ci_validate_image.py").read_text(encoding="utf-8")
        self.assertIn("pure profile must not contain proxy bundle file", validator)
        self.assertIn("proxy-bundles profile missing required file", validator)

    def test_signing_tools_share_one_parallel_make(self):
        text = BUILD_WORKFLOW.read_text(encoding="utf-8")
        block = text.split("- name: Prepare persistent package signing keys\n", 1)[1].split("\n      - name:", 1)[0]
        self.assertEqual(block.count("/usr/bin/time -v make"), 1)
        self.assertIn('-j"$(nproc)"', block)
        for target in (
            "tools/libdeflate/compile",
            "tools/ninja/compile",
            "tools/ccache/compile",
            "package/system/ucert/host/compile",
        ):
            self.assertIn(target, block)

    def test_go_cache_key_covers_toolchain_script_and_runner(self):
        toolchain = {
            "version": "1.0",
            "url": "https://go.dev/dl/go{version}.linux-{arch}.tar.gz",
            "sha256": {"amd64": "a" * 64},
            "size": {"amd64": 1},
        }
        baseline = PREPARE_GO.cache_key(toolchain, "x86_64", "Linux", b"script")
        self.assertEqual(baseline, PREPARE_GO.cache_key(toolchain, "x86_64", "Linux", b"script"))
        self.assertEqual(baseline, PREPARE_GO.cache_key(toolchain, "AMD64", "Linux", b"script"))
        for field, value in (("version", "2.0"), ("url", "https://example.com/{version}-{arch}")):
            changed = dict(toolchain)
            changed[field] = value
            self.assertNotEqual(baseline, PREPARE_GO.cache_key(changed, "x86_64", "Linux", b"script"))
        for machine, system, script in (("aarch64", "Linux", b"script"), ("x86_64", "Darwin", b"script"), ("x86_64", "Linux", b"changed")):
            self.assertNotEqual(baseline, PREPARE_GO.cache_key(toolchain, machine, system, script))
        self.assertIn("ars2-go-v2-${{ steps.go_inputs.outputs.cache_key }}", BUILD_WORKFLOW.read_text(encoding="utf-8"))

    def test_ccache_survives_failure_but_not_cancellation(self):
        text = BUILD_WORKFLOW.read_text(encoding="utf-8")
        block = text.split("- name: Save compiler cache\n", 1)[1].split("\n      - name:", 1)[0]
        self.assertIn("!cancelled()", block)
        self.assertIn("steps.build_required.outputs.required == 'true'", block)
        self.assertIn("uses: actions/cache/save@v6", block)
        self.assertIn(".cache/ccache", block)

    def test_host_cache_refresh_preserves_autotools_dependencies(self):
        text = BUILD_WORKFLOW.read_text(encoding="utf-8")
        block = text.split("- name: Refresh exact host cache timestamps\n", 1)[1].split("\n      - name:", 1)[0]
        self.assertIn('epoch=$(git -C .build/istoreos show -s --format=%ct HEAD)', block)
        self.assertIn('-exec touch -d "@$epoch" {} +', block)
        self.assertIn('.build/istoreos/dl', block)
        self.assertNotIn('-exec touch {} +', block)

    def test_full_build_steps_have_an_explicit_cache_miss_guard(self):
        text = BUILD_WORKFLOW.read_text(encoding="utf-8")
        for step in (
            "Prepare ARS2 source tree",
            "Prepare persistent package signing keys",
            "Download all sources",
            "Build ARS2",
            "Validate generated sysupgrade",
        ):
            with self.subTest(step=step):
                block = text.split(f"- name: {step}\n", 1)[1].split("\n      - name:", 1)[0]
                self.assertIn("steps.build_required.outputs.required == 'true'", block)


if __name__ == "__main__":
    unittest.main()
