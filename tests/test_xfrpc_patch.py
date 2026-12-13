import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("patch_xfrpc", ROOT / "scripts-mac/patch_xfrpc.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


INIT = """handle_http() {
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

VIEW = """return view.extend({
	render: function() {
		let m, s, o;
		m = new form.Map('xfrpc', _('xfrpc'));
		s = m.section(form.NamedSection, 'common', 'xfrpc');
		s.tab('common', _('Common Settings'));
		s.tab('init', _('Startup Settings'));
		o = s.taboption('init', form.SectionValue, 'init', form.TypedSection, 
			'xfrp', _('Startup Settings'));
		s = o.subsection;
		s.anonymous = true;
		s.dynamic = true;

		o = s.option(form.Flag, 'disabled', _('Disabled xfrpc service'));
		o.datatype = 'bool';
		o.optional = true;

		o = s.option(form.ListValue, 'loglevel', _('Log level'), 
			_('LogLevel'));
		o.value(7, _('Info'));

		s = m.section(form.GridSection, 'xfrpc', _('Proxy Settings'));
		s.option(form.Value, 'type', _('Proxy type'));
		o = s.taboption('general', form.ListValue, 'type', _('Proxy type'),
			_('Valid values include "tcp", "http", "https".'));
		o.value('tcp');
		o.depends.apply(o, [{type: 'tcp'}]);
		return m.render();
	}
});
"""


class XfrpcPatchTest(unittest.TestCase):
    def apply_patch(self, root):
        init = root / "xfrpc.init"
        view = root / "xfrpc.js"
        init.write_text(INIT, encoding="utf-8")
        view.write_text(VIEW, encoding="utf-8")
        previous = sys.argv
        try:
            sys.argv = ["patch_xfrpc.py", str(init), str(view)]
            MODULE.main()
            MODULE.main()
        finally:
            sys.argv = previous
        return init.read_text(encoding="utf-8"), view.read_text(encoding="utf-8")

    def test_luci_and_legacy_configs_are_supported(self):
        with tempfile.TemporaryDirectory() as temporary:
            init, view = self.apply_patch(Path(temporary))
            self.assertEqual(init.count('config_foreach handle_luci_proxy xfrpc "$conf_file"'), 1)
            self.assertEqual(init.count("handle_luci_proxy() {"), 1)
            self.assertNotIn("\r", init)
            self.assertNotIn("\r", view)
            self.assertIn('config_get proxy_type "$section" type', init)
            for proxy_type in ("tcp", "udp", "http", "https", "socks5", "iod"):
                self.assertIn(f'{proxy_type}) handle_{proxy_type} "$section" "$config"', init)
            self.assertIn('config_foreach handle_tcp tcp "$conf_file"', init)
            self.assertIn("s.taboption('init', form.Flag, 'enabled'", view)
            self.assertNotIn("form.Flag, 'disabled'", view)
            self.assertEqual(view.count("form.ListValue, 'type'"), 1)
            self.assertIn("o.value('udp');", view)
            self.assertIn("[{type: 'tcp'}, {type: 'udp'}]", view)
            self.assertIn('config_foreach handle_udp udp "$conf_file"', init)
            self.assertEqual(init.count("handle_udp() {"), 1)
            self.assertNotIn("form.Value, 'type'", view)

    def test_unknown_upstream_content_is_rejected(self):
        with self.assertRaises(SystemExit):
            MODULE.replace_once(Path("xfrpc.init"), "different\n", "service_triggers() {\n", "patched\n")


if __name__ == "__main__":
    unittest.main()
