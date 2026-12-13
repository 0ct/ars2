#!/usr/bin/env python3
import sys
from pathlib import Path


def replace_once(path, text, old, new):
    if new:
        if new in text:
            return text
    elif old not in text:
        return text
    if text.count(old) == 1:
        return text.replace(old, new, 1)
    raise SystemExit(f"unexpected xfrpc content in {path}")


def main():
    init_path = Path(sys.argv[1])
    view_path = Path(sys.argv[2])
    text = init_path.read_text(encoding="utf-8")
    text = replace_once(
        init_path,
        text,
        "service_triggers() {\n",
        """handle_luci_proxy() {
	local section="$1"
	local config="$2"
	local proxy_type

	[ "$section" = common ] && return 0
	config_get proxy_type "$section" type
	case "$proxy_type" in
		tcp) handle_tcp "$section" "$config" ;;
		http) handle_http "$section" "$config" ;;
		https) handle_https "$section" "$config" ;;
		socks5) handle_socks5 "$section" "$config" ;;
		iod) handle_iod "$section" "$config" ;;
		*)
			echo "Error: Invalid or missing proxy type '$proxy_type' in '$section'"
			return 1
			;;
	esac
}

service_triggers() {
""",
    )
    text = replace_once(
        init_path,
        text,
        '\tconfig_foreach handle_xfrpc xfrpc "$conf_file"\n',
        '\tconfig_foreach handle_xfrpc xfrpc "$conf_file"\n'
        '\tconfig_foreach handle_luci_proxy xfrpc "$conf_file"\n',
    )
    init_text = text
    text = view_path.read_text(encoding="utf-8")
    text = replace_once(
        view_path,
        text,
        "\t\ts.option(form.Value, 'type', _('Proxy type'));\n",
        "",
    )
    old_startup = """\t\to = s.taboption('init', form.SectionValue, 'init', form.TypedSection, 
\t\t\t'xfrp', _('Startup Settings'));
\t\ts = o.subsection;
\t\ts.anonymous = true;
\t\ts.dynamic = true;

\t\to = s.option(form.Flag, 'disabled', _('Disabled xfrpc service'));
\t\to.datatype = 'bool';
\t\to.optional = true;

\t\to = s.option(form.ListValue, 'loglevel', _('Log level'), 
"""
    new_startup = """\t\to = s.taboption('init', form.Flag, 'enabled', _('Enable xfrpc service'));
\t\to.default = 0;
\t\to.rmempty = false;

\t\to = s.taboption('init', form.ListValue, 'loglevel', _('Log level'), 
"""
    text = replace_once(view_path, text, old_startup, new_startup)
    init_path.write_text(init_text, encoding="utf-8", newline="\n")
    view_path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
