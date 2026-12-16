import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("patch_xfrpc", ROOT / "scripts-mac/patch_xfrpc.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


INIT = """handle_xfrpc() {
    case "$section" in
        common)
            uci_validate_section xfrpc xfrpc common
            ;;
    esac

    # Write the validated settings to the config file
}
handle_http() {
	return 0
}
start_service() {
	local conf_file="/var/etc/$NAME.ini"

	> "$conf_file"
	config_load "$NAME"
	config_foreach handle_xfrpc xfrpc "$conf_file"
	config_foreach handle_tcp tcp "$conf_file"
	config_foreach handle_udp udp "$conf_file"
	config_foreach handle_http http "$conf_file"
	config_foreach handle_https https "$conf_file"
	config_foreach handle_socks5 socks5 "$conf_file"
	config_foreach handle_iod iod "$conf_file"
}
service_triggers() {
	procd_add_reload_trigger "$NAME"
}
"""


class XfrpcPatchTest(unittest.TestCase):
    def apply_patch(self, root):
        init = root / "xfrpc.init"
        init.write_text(INIT, encoding="utf-8")
        makefile = root / "Makefile"
        makefile.write_text(
            "PKG_VERSION:=5.06.909\n"
            "PKG_HASH:=7742bedbe929f5bfb386af2025de744aa38bc6f531e1f86a1fbb7318e3ec8f72\n",
            encoding="utf-8",
        )
        previous = sys.argv
        try:
            sys.argv = ["patch_xfrpc.py", str(init), str(makefile)]
            MODULE.main()
            MODULE.main()
        finally:
            sys.argv = previous
        return init.read_text(encoding="utf-8"), makefile.read_text(encoding="utf-8")

    def test_luci_and_legacy_configs_are_supported(self):
        with tempfile.TemporaryDirectory() as temporary:
            init, makefile = self.apply_patch(Path(temporary))
            self.assertEqual(init.count('config_foreach handle_luci_proxy xfrpc "$temp_file"'), 1)
            self.assertEqual(init.count("handle_luci_proxy() {"), 1)
            self.assertIn('mv "$temp_file" "$conf_file"', init)
            self.assertNotIn("\r", init)
            self.assertIn('config_get proxy_type "$section" type', init)
            self.assertIn('section_type=$(uci -q get "$NAME.$section")', init)
            self.assertIn('[ "$section_type" = xfrpc ] || return 0', init)
            self.assertIn('esac\n\n    # Write the validated settings', init.split('handle_xfrpc() {', 1)[1])
            self.assertRegex(
                init.split('handle_xfrpc() {', 1)[1].split('handle_udp() {', 1)[0],
                r'\*\)\s+return 0',
            )
            for proxy_type in ("tcp", "udp", "http", "https", "socks5", "iod"):
                self.assertIn(f'{proxy_type}) handle_{proxy_type} "$section" "$config"', init)
            self.assertIn('config_foreach handle_tcp tcp "$temp_file"', init)
            self.assertIn('config_foreach handle_udp udp "$temp_file"', init)
            self.assertEqual(init.count("handle_udp() {"), 1)
            self.assertIn("PKG_VERSION:=5.11.1004", makefile)
            self.assertIn("PKG_HASH:=78d7cedce42b0101c330de594e94f9851f04db21bc482eee14d30432de4dfadf", makefile)

    def run_init(self, scenario):
        sh = shutil.which("sh")
        if not sh:
            self.skipTest("POSIX shell is unavailable")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            init, _ = self.apply_patch(root)
            init = init.replace('"/var/etc/$NAME.ini"', '"$TEST_CONF_FILE"')
            init += r'''
config_load() {
    [ "$SCENARIO" != duplicate ]
}
uci() {
    [ "$1 $2" = "-q get" ] || return 1
    echo xfrpc
}
config_get() {
    [ "$3" = type ] || return 1
    case "$SCENARIO" in
        invalid-type) proxy_type=bogus ;;
        *) proxy_type=udp ;;
    esac
}
uci_validate_section() {
    enabled=1
    loglevel=0
    server_addr=server.example
    server_port=7000
    token=token
    local_ip=127.0.0.1
    local_port=1000
    remote_port=2000
    [ "$SCENARIO" != invalid-udp ] || [ "$1 $2" != "xfrpc udp" ]
}
handle_tcp() {
    echo "[$1]" >> "$2"
    echo "type = tcp" >> "$2"
}
handle_https() { return 0; }
handle_socks5() { return 0; }
handle_iod() { return 0; }
config_foreach() {
    local handler="$1"
    local config="$3"
    [ "$SCENARIO" != duplicate ] || return 0
    case "$handler" in
        handle_xfrpc) "$handler" common "$config" ;;
        handle_luci_proxy)
            case "$SCENARIO" in
                invalid-type) "$handler" invalid "$config" ;;
                valid|invalid-udp) "$handler" proxy "$config" ;;
            esac
            ;;
        handle_tcp)
            [ "$SCENARIO" != valid ] || "$handler" legacy "$config"
            ;;
        *) return 0 ;;
    esac
}
procd_open_instance() { echo open >> "$PROCD_LOG"; }
procd_set_param() { echo set >> "$PROCD_LOG"; }
procd_close_instance() { echo close >> "$PROCD_LOG"; }
start_service
'''
            script = root / "run.init"
            script.write_bytes(init.encode("utf-8"))
            conf = root / "xfrpc.ini"
            conf.write_bytes(b"known-good\n")
            procd_log = root / "procd.log"
            env = os.environ.copy()
            env.update({
                "SCENARIO": scenario,
                "TEST_CONF_FILE": conf.as_posix(),
                "PROCD_LOG": procd_log.as_posix(),
            })
            result = subprocess.run([sh, str(script)], env=env, capture_output=True, text=True, check=False)
            return result, conf.read_bytes(), procd_log.read_text(encoding="utf-8") if procd_log.exists() else ""

    def test_start_service_rejects_invalid_config_and_preserves_last_good_file(self):
        for scenario in ("duplicate", "invalid-type", "invalid-udp"):
            with self.subTest(scenario=scenario):
                result, config, procd = self.run_init(scenario)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(config, b"known-good\n")
                self.assertEqual(procd, "")

    def test_valid_luci_and_legacy_sections_generate_one_entry_each(self):
        first, config, procd = self.run_init("valid")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("open\n", procd)
        self.assertEqual(config.count(b"[proxy]\ntype = udp\n"), 1)
        self.assertEqual(config.count(b"[legacy]\ntype = tcp\n"), 1)
        second, repeated, _ = self.run_init("valid")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(repeated, config)

    def test_docs_describe_ipkg_and_apk_conflict_declarations(self):
        for relative in ("README.md", "scripts/README.md"):
            with self.subTest(document=relative):
                text = (ROOT / relative).read_text(encoding="utf-8")
                self.assertRegex(text, r"`CONFLICTS:=luci-app-xfrpc`[^\n]*ipkg[^\n]*APK")
                self.assertRegex(text, r"`DEPENDS`[^\n]*`\+xfrpc \+luci-base`")
                self.assertIn("patch_apk_conflicts.py", text)
                self.assertNotIn("+!luci-app-xfrpc", text)
                self.assertNotIn("preinst", text)
                self.assertNotIn("新包与上游 `luci-app-xfrpc` 冲突，集成流程不再删除后者文件。", text)

    def test_remote_feed_preserves_legacy_cbi_and_package_boundaries(self):
        self.assertFalse((ROOT / "feeds/ars2").exists())
        for relative in (
            "istoreos-tree/target/linux/armsr/base-files/usr/lib/lua/luci/controller/admin/xfrpc.lua",
            "istoreos-tree/target/linux/armsr/base-files/usr/lib/lua/luci/model/cbi/xfrpc.lua",
        ):
            self.assertFalse((ROOT / relative).exists())
        apply_script = (ROOT / "scripts/apply_ars2.sh").read_text(encoding="utf-8")
        self.assertNotIn("feeds/luci/applications/luci-app-xfrpc", apply_script)
        self.assertIn(
            'python3 "$ROOT/scripts-mac/patch_xfrpc.py" feeds/packages/net/xfrpc/files/xfrpc.init feeds/packages/net/xfrpc/Makefile',
            apply_script,
        )

        manifest = json.loads((ROOT / "components.json").read_text(encoding="utf-8"))
        components = {component["id"]: component for component in manifest["components"]}
        self.assertEqual(components["xfrpc-luci"]["strategy"], "strict-patch")
        self.assertEqual(components["xfrpc-luci"]["patch_args"], ["files/xfrpc.init", "Makefile"])
        self.assertEqual(
            components["xfrpc-luci-feed"],
            {
                "id": "xfrpc-luci-feed",
                "strategy": "feed",
                "feed": "ars2",
                "package": "luci-app-ars2-xfrpc",
                "upstream": "feeds/packages/net/xfrpc",
            },
        )
        self.assertIn("package/feeds/ars2/luci-app-ars2-xfrpc/Makefile", manifest["required_integrated"])
        lock = json.loads((ROOT / "upstream.lock").read_text(encoding="utf-8"))
        self.assertIn(
            {
                "name": "ars2",
                "repository": "https://github.com/0ct/ars2-feed.git",
                "commit": "e46690e50b498f8d9323eb8ae5b0233b318f5a07",
            },
            lock["feeds"],
        )

    def test_invalid_makefile_does_not_modify_init(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            init = root / "xfrpc.init"
            makefile = root / "Makefile"
            init.write_bytes(INIT.encode("utf-8"))
            makefile.write_text("unknown\n", encoding="utf-8")
            original = init.read_bytes()
            previous = sys.argv
            try:
                sys.argv = ["patch_xfrpc.py", str(init), str(makefile)]
                with self.assertRaises(SystemExit):
                    MODULE.main()
            finally:
                sys.argv = previous
            self.assertEqual(init.read_bytes(), original)

    def test_unknown_upstream_content_is_rejected(self):
        with self.assertRaises(SystemExit):
            MODULE.replace_once(Path("xfrpc.init"), "different\n", "service_triggers() {\n", "patched\n")


if __name__ == "__main__":
    unittest.main()
