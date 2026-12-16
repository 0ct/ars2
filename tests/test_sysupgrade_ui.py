import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "patch_ars2_sysupgrade_ui", ROOT / "scripts-mac/patch_ars2_sysupgrade_ui.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
NODE = os.environ.get("NODE") or shutil.which("node")


class SysupgradeUiPatchTest(unittest.TestCase):
    def test_const_and_var_upstream_keep_full_validation(self):
        for keyword in ("const", "var"):
            with self.subTest(keyword=keyword), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                source = root / "flash.js"
                menu = root / "menu.json"
                declaration = MODULE.declaration.replace("const ", f"{keyword} ", 1)
                timeout = MODULE.timeout.replace("const ", f"{keyword} ", 1)
                source.write_text(
                    "\n".join(
                        (
                            declaration,
                            MODULE.validation,
                            MODULE.test,
                            timeout,
                            "\t\t\t\tui.showModal(_('Flash image?'), body);\n\t\t\t}, this, ev.target))\n\t\t\t.catch(function(e) { ui.addNotification(null, E('p', e.message)) })",
                            "'192.168.1.1' '192.168.1.1' '192.168.1.1'",
                        )
                    ),
                    encoding="utf-8",
                )
                menu.write_text('{"path": "system/flash"}\n', encoding="utf-8")
                with mock.patch.object(sys, "argv", [str(SPEC.origin), str(source), str(menu)]):
                    MODULE.main()
                output = source.with_name("flash_ars2.js").read_text(encoding="utf-8")
                self.assertNotIn("callSystemValidateFirmwareImage = rpc.declare", output)
                self.assertIn(MODULE.validated, output)
                self.assertIn(MODULE.tested, output)
                self.assertIn("L.env.rpctimeout = 120", output)
                self.assertNotIn("192.168.1.1", output)
                self.assertEqual(output.count("192.168.100.1"), 3)
                self.assertIn("system/flash_ars2", menu.read_text(encoding="utf-8"))
                self.assertIn(MODULE.validation, source.read_text(encoding="utf-8"))

    @unittest.skipUnless(NODE, "Node.js is required to execute the generated LuCI view")
    def test_failures_close_blocking_modal_and_allow_retry(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "flash.js"
            menu = root / "menu.json"
            handler = (ROOT / "tests/sysupgrade_ui_handler_fixture.js").read_text(encoding="utf-8")
            source.write_text(
                "".join(
                    (
                        MODULE.declaration,
                        "\n",
                        MODULE.timeout,
                        "\n'192.168.1.1'; '192.168.1.1'; '192.168.1.1';\n",
                        "return view.extend({\n",
                        handler,
                        "});\n",
                    )
                ),
                encoding="utf-8",
            )
            menu.write_text('{"path": "system/flash"}\n', encoding="utf-8")
            environment = dict(os.environ, PYTHONUTF8="1")
            subprocess.run(
                [sys.executable, str(SPEC.origin), str(source), str(menu)],
                check=True,
                capture_output=True,
                env=environment,
            )
            result = subprocess.run(
                [
                    NODE,
                    str(ROOT / "tests/sysupgrade_ui_harness.cjs"),
                    str(source.with_name("flash_ars2.js")),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=environment,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("sysupgrade UI behavior: PASS", result.stdout)

    def test_unknown_upstream_content_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "flash.js"
            menu = root / "menu.json"
            source.write_text("unexpected\n", encoding="utf-8")
            menu.write_text('{"path": "system/flash"}\n', encoding="utf-8")
            with mock.patch.object(sys, "argv", [str(SPEC.origin), str(source), str(menu)]):
                with self.assertRaises(SystemExit):
                    MODULE.main()
            self.assertFalse(source.with_name("flash_ars2.js").exists())


if __name__ == "__main__":
    unittest.main()
