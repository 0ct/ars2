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
    if len(sys.argv) != 3:
        raise SystemExit("usage: patch_xfrpc.py XFRPC_INIT XFRPC_MAKEFILE")
    init_path = Path(sys.argv[1])
    text = init_path.read_text(encoding="utf-8")
    if "handle_luci_proxy() {" not in text:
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
        """            ;;
    esac

    # Write the validated settings to the config file
""",
        """            ;;
        *)
            return 0
            ;;
    esac

    # Write the validated settings to the config file
""",
    )
    text = replace_once(
        init_path,
        text,
        '\t[ "$section" = common ] && return 0\n\tconfig_get proxy_type "$section" type\n',
        '\t[ "$section" = common ] && return 0\n'
        '\tlocal section_type\n'
        '\tsection_type=$(uci -q get "$NAME.$section")\n'
        '\t[ "$section_type" = xfrpc ] || return 0\n'
        '\tconfig_get proxy_type "$section" type\n',
    )
    text = replace_once(
        init_path,
        text,
        '\tconfig_foreach handle_xfrpc xfrpc "$conf_file"\n',
        '\tconfig_foreach handle_xfrpc xfrpc "$conf_file"\n'
        '\tconfig_foreach handle_luci_proxy xfrpc "$conf_file"\n',
    )
    text = replace_once(
        init_path,
        text,
        "handle_http() {\n",
        """handle_udp() {
	local section="$1"
	local config="$2"

	uci_validate_section xfrpc udp $section \
		'enabled:bool:1' \
		'local_ip:host' \
		'local_port:uinteger' \
		'remote_port:uinteger' \
		'start_time:string' \
		'end_time:string'

	[ $enabled = 0 ] && return
	echo "[${section}]" >> "$config"
	echo "type = udp" >> "$config"
	[ -z "$local_ip" ] || echo "local_ip = $local_ip" >> "$config"
	[ -z "$local_port" ] || echo "local_port = $local_port" >> "$config"
	[ -z "$remote_port" ] || echo "remote_port = $remote_port" >> "$config"
	[ -z "$start_time" ] || echo "start_time = $start_time" >> "$config"
	[ -z "$end_time" ] || echo "end_time = $end_time" >> "$config"
}

handle_http() {
""",
    )
    text = replace_once(
        init_path,
        text,
        '\t\ttcp) handle_tcp "$section" "$config" ;;\n',
        '\t\ttcp) handle_tcp "$section" "$config" ;;\n'
        '\t\tudp) handle_udp "$section" "$config" ;;\n',
    )
    text = replace_once(
        init_path,
        text,
        '\tconfig_foreach handle_tcp tcp "$conf_file"\n',
        '\tconfig_foreach handle_tcp tcp "$conf_file"\n'
        '\tconfig_foreach handle_udp udp "$conf_file"\n',
    )
    init_path.write_text(text, encoding="utf-8", newline="\n")

    makefile_path = Path(sys.argv[2])
    makefile = makefile_path.read_text(encoding="utf-8")
    makefile = replace_once(makefile_path, makefile, "PKG_VERSION:=5.06.909", "PKG_VERSION:=5.11.1004")
    makefile = replace_once(
        makefile_path,
        makefile,
        "PKG_HASH:=7742bedbe929f5bfb386af2025de744aa38bc6f531e1f86a1fbb7318e3ec8f72",
        "PKG_HASH:=78d7cedce42b0101c330de594e94f9851f04db21bc482eee14d30432de4dfadf",
    )
    makefile_path.write_text(makefile, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
