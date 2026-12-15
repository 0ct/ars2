import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts-mac/patch_apk_conflicts.py"
UPSTREAM_DEPENDS = '\t\t--info "depends:$$(foreach depends,$$(subst $$(comma),$$(space),$$(subst $$(space),,$$(subst $$(paren_right),,$$(subst $$(paren_left),,$$(Package/$(1)/DEPENDS))))),$$(depends))" \\\n'
PATCHED_DEPENDS = '\t\t--info "depends:$$(foreach depends,$$(subst $$(comma),$$(space),$$(subst $$(space),,$$(subst $$(paren_right),,$$(subst $$(paren_left),,$$(Package/$(1)/DEPENDS))))),$$(depends)) $$(addprefix !,$$(CONFLICTS))" \\\n'
UPSTREAM = "\t$(FAKEROOT) $(STAGING_DIR_HOST)/bin/apk mkpkg \\\n" + UPSTREAM_DEPENDS + '\t\t--files "$$(IDIR_$(1))" \\\n'
PATCHED = "\t$(FAKEROOT) $(STAGING_DIR_HOST)/bin/apk mkpkg \\\n" + PATCHED_DEPENDS + '\t\t--files "$$(IDIR_$(1))" \\\n'


class ApkConflictsPatchTest(unittest.TestCase):
    def run_patch(self, path):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(path)],
            check=False,
            capture_output=True,
            text=True,
        )

    def test_only_apk_depends_expression_is_converted(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "package-pack.mk"
            path.write_bytes(UPSTREAM.encode("utf-8"))

            result = self.run_patch(path)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(path.read_bytes(), PATCHED.encode("utf-8"))

    def test_patch_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "package-pack.mk"
            path.write_bytes(UPSTREAM.encode("utf-8"))
            first = self.run_patch(path)
            self.assertEqual(first.returncode, 0, first.stderr)
            patched = path.read_bytes()

            second = self.run_patch(path)

            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(path.read_bytes(), patched)

    def test_unknown_or_ambiguous_content_is_rejected_without_writes(self):
        inputs = (
            "unknown\n",
            UPSTREAM.replace("$$(paren_right)", "$$(unexpected)"),
            UPSTREAM + PATCHED,
            PATCHED + PATCHED,
        )
        for text in inputs:
            with self.subTest(text=text), tempfile.TemporaryDirectory() as temporary:
                path = Path(temporary) / "package-pack.mk"
                original = text.encode("utf-8")
                path.write_bytes(original)

                result = self.run_patch(path)

                self.assertNotEqual(result.returncode, 0)
                self.assertIn("APK CONFLICTS patch did not apply", result.stderr)
                self.assertEqual(path.read_bytes(), original)

    def test_component_and_integration_entry_are_declared(self):
        manifest = json.loads((ROOT / "components.json").read_text(encoding="utf-8"))
        components = {component["id"]: component for component in manifest["components"]}
        component = dict(components["apk-conflicts"])
        lifecycle = component.pop("lifecycle")
        self.assertEqual(
            component,
            {
                "id": "apk-conflicts",
                "strategy": "strict-patch",
                "local": "scripts-mac/patch_apk_conflicts.py",
                "upstream": "include",
                "patch_args": ["package-pack.mk"],
            },
        )
        self.assertEqual(lifecycle["verify"], "tests/test_apk_conflicts.py")
        apply_script = (ROOT / "scripts/apply_ars2.sh").read_text(encoding="utf-8")
        invocation = 'python3 "$ROOT/scripts-mac/patch_apk_conflicts.py" include/package-pack.mk'
        self.assertEqual(apply_script.count(invocation), 1)


if __name__ == "__main__":
    unittest.main()
