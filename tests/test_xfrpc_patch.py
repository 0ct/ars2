import importlib.util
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
            self.assertEqual(init.count('config_foreach handle_luci_proxy xfrpc "$conf_file"'), 1)
            self.assertEqual(init.count("handle_luci_proxy() {"), 1)
            self.assertNotIn("\r", init)
            self.assertIn('config_get proxy_type "$section" type', init)
            self.assertIn('section_type=$(uci -q get "$NAME.$section")', init)
            self.assertIn('[ "$section_type" = xfrpc ] || return 0', init)
            self.assertIn('esac\n\n    # Write the validated settings', init.split('handle_xfrpc() {', 1)[1])
            self.assertIn('*)\n            return 0', init.split('handle_xfrpc() {', 1)[1].split('handle_http() {', 1)[0])
            for proxy_type in ("tcp", "udp", "http", "https", "socks5", "iod"):
                self.assertIn(f'{proxy_type}) handle_{proxy_type} "$section" "$config"', init)
            self.assertIn('config_foreach handle_tcp tcp "$conf_file"', init)
            self.assertIn('config_foreach handle_udp udp "$conf_file"', init)
            self.assertEqual(init.count("handle_udp() {"), 1)
            self.assertIn("PKG_VERSION:=5.11.1004", makefile)
            self.assertIn("PKG_HASH:=78d7cedce42b0101c330de594e94f9851f04db21bc482eee14d30432de4dfadf", makefile)

    def test_legacy_cbi_replaces_the_broken_javascript_view(self):
        controller = ROOT / "istoreos-tree/target/linux/armsr/base-files/usr/lib/lua/luci/controller/admin/xfrpc.lua"
        model = ROOT / "istoreos-tree/target/linux/armsr/base-files/usr/lib/lua/luci/model/cbi/xfrpc.lua"
        self.assertIn('entry({"admin", "services", "xfrpc"}', controller.read_text(encoding="utf-8"))
        text = model.read_text(encoding="utf-8")
        for expected in ('DummyValue, "_status"', 'Flag, "enabled"', 'proxy_type:value("udp")', 'return section ~= "common"'):
            self.assertIn(expected, text)
        apply_script = (ROOT / "scripts/apply_ars2.sh").read_text(encoding="utf-8")
        profile_script = (ROOT / "scripts/apply_build_profile.py").read_text(encoding="utf-8")
        self.assertIn("apply_build_profile.py", apply_script)
        self.assertIn("feeds/luci/applications/luci-app-xfrpc/htdocs/luci-static/resources/view/xfrpc.js", profile_script)
        self.assertIn('if profile == "proxy-bundles":', profile_script)

    def test_unknown_upstream_content_is_rejected(self):
        with self.assertRaises(SystemExit):
            MODULE.replace_once(Path("xfrpc.init"), "different\n", "service_triggers() {\n", "patched\n")


if __name__ == "__main__":
    unittest.main()
