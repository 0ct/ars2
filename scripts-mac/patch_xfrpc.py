#!/usr/bin/env python3
import os
import re
import sys
from pathlib import Path


def replace_once(path, text, old, new):
    if new in text:
        return text
    if old not in text or text.count(old) != 1:
        raise SystemExit(f"unexpected xfrpc content in {path}")
    return text.replace(old, new, 1)


def write_text(path, text):
    temporary = path.with_name(f".{path.name}.ars2.{os.getpid()}")
    try:
        temporary.write_text(text, encoding="utf-8", newline="\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def patch_luci_proxy(path, text):
    if "handle_luci_proxy() {" not in text:
        text = replace_once(
            path,
            text,
            "service_triggers() {\n",
            """handle_luci_proxy() {
\tlocal section="$1"
\tlocal config="$2"
\tlocal proxy_type

\t[ "$section" = common ] && return 0
\tconfig_get proxy_type "$section" type
\tcase "$proxy_type" in
\t\ttcp) handle_tcp "$section" "$config" ;;
\t\tudp) handle_udp "$section" "$config" ;;
\t\thttp) handle_http "$section" "$config" ;;
\t\thttps) handle_https "$section" "$config" ;;
\t\tsocks5) handle_socks5 "$section" "$config" ;;
\t\tiod) handle_iod "$section" "$config" ;;
\t\t*)
\t\t\techo "Error: Invalid or missing proxy type '$proxy_type' in '$section'"
\t\t\treturn 1
\t\t\t;;
\tesac
}

service_triggers() {
""",
        )

    if 'section_type=$(uci -q get "$NAME.$section")' not in text:
        text = re.sub(
            r'(\t\[ "\$section" = common \] && return 0\n)(\tconfig_get proxy_type "\$section" type)',
            r'\1\tlocal section_type\n\tsection_type=$(uci -q get "$NAME.$section")\n\t[ "$section_type" = xfrpc ] || return 0\n\2',
            text,
            count=1,
        )

    start = text.find("handle_xfrpc() {")
    end = text.find("\n}\n", start)
    if start >= 0 and end >= 0:
        block = text[start : end + 3]
        if re.search(r"^[ \t]*\*\)", block, re.M) is None:
            block = re.sub(
                r"(\n[ \t]*)esac\n",
                r"\1*)\n\1\treturn 0\n\1\t;;\n\1esac\n",
                block,
                count=1,
            )
            text = text[:start] + block + text[end + 3 :]

    if 'udp) handle_udp "$section" "$config"' not in text:
        text = replace_once(
            path,
            text,
            '\t\ttcp) handle_tcp "$section" "$config" ;;\n',
            '\t\ttcp) handle_tcp "$section" "$config" ;;\n'
            '\t\tudp) handle_udp "$section" "$config" ;;\n',
        )
    return text


def patch_udp(path, text):
    if "handle_udp() {" not in text:
        text = replace_once(
            path,
            text,
            "handle_http() {\n",
            """handle_udp() {
\tlocal section="$1"
\tlocal config="$2"

\tuci_validate_section xfrpc udp $section \\
\t\t'enabled:bool:1' \\
\t\t'local_ip:host' \\
\t\t'local_port:uinteger' \\
\t\t'remote_port:uinteger' \\
\t\t'start_time:string' \\
\t\t'end_time:string' || return 1

\t[ $enabled = 0 ] && return
\techo "[${section}]" >> "$config"
\techo "type = udp" >> "$config"
\t[ -z "$local_ip" ] || echo "local_ip = $local_ip" >> "$config"
\t[ -z "$local_port" ] || echo "local_port = $local_port" >> "$config"
\t[ -z "$remote_port" ] || echo "remote_port = $remote_port" >> "$config"
\t[ -z "$start_time" ] || echo "start_time = $start_time" >> "$config"
\t[ -z "$end_time" ] || echo "end_time = $end_time" >> "$config"
}

handle_http() {
""",
        )

    start = text.find("handle_udp() {")
    end = text.find("\n}\n", start)
    if start >= 0 and end >= 0:
        block = text[start : end + 3]
        if "|| return 1" not in block:
            block = re.sub(
                r'(\tuci_validate_section xfrpc udp \$section.*?)(\n\n\t\[ \$enabled = 0 \] && return)',
                r'\1 || return 1\2',
                block,
                count=1,
                flags=re.S,
            )
            text = text[:start] + block + text[end + 3 :]
    return text


def patch_start_service(path, text):
    start = text.find("start_service() {")
    if start < 0:
        raise SystemExit(f"xfrpc start_service is missing in {path}")
    if ".ars2.$$" in text[start : text.find("\n}\n", start) + 3]:
        return text
    end = text.find("\n}\n", start)
    if end < 0:
        raise SystemExit(f"xfrpc start_service is incomplete in {path}")
    replacement = """start_service() {
\tlocal conf_file="/var/etc/$NAME.ini"
\tlocal temp_file="${conf_file}.ars2.$$"

\trm -f "$temp_file"
\t: > "$temp_file"
\tif ! config_load "$NAME"; then
\t\trm -f "$temp_file"
\t\treturn 1
\tfi
\tif ! uci_validate_section xfrpc xfrpc common \\
\t\t'enabled:bool:0' \\
\t\t'loglevel:uinteger:0'; then
\t\trm -f "$temp_file"
\t\treturn 1
\tfi
\tif [ "$enabled" = 0 ]; then
\t\trm -f "$temp_file"
\t\techo "xfrpc service disabled"
\t\treturn 0
\tfi
\tif ! config_foreach handle_xfrpc xfrpc "$temp_file" ||
\t   ! config_foreach handle_luci_proxy xfrpc "$temp_file" ||
\t   ! config_foreach handle_tcp tcp "$temp_file" ||
\t   ! config_foreach handle_udp udp "$temp_file" ||
\t   ! config_foreach handle_http http "$temp_file" ||
\t   ! config_foreach handle_https https "$temp_file" ||
\t   ! config_foreach handle_socks5 socks5 "$temp_file" ||
\t   ! config_foreach handle_iod iod "$temp_file"; then
\t\trm -f "$temp_file"
\t\treturn 1
\tfi
\tmv "$temp_file" "$conf_file"

\tprocd_open_instance
\tprocd_set_param command "$PROG" -c "$conf_file" -s -f -d $loglevel
\tprocd_set_param file "$conf_file"
\tprocd_set_param respawn
\tprocd_close_instance
}"""
    return text[:start] + replacement + "\n" + text[end + 3 :]


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: patch_xfrpc.py XFRPC_INIT XFRPC_MAKEFILE")
    init_path = Path(sys.argv[1])
    text = init_path.read_text(encoding="utf-8")
    text = patch_luci_proxy(init_path, text)
    text = patch_udp(init_path, text)
    text = patch_start_service(init_path, text)

    makefile_path = Path(sys.argv[2])
    makefile = makefile_path.read_text(encoding="utf-8")
    makefile = replace_once(makefile_path, makefile, "PKG_VERSION:=5.06.909", "PKG_VERSION:=5.11.1004")
    makefile = replace_once(
        makefile_path,
        makefile,
        "PKG_HASH:=7742bedbe929f5bfb386af2025de744aa38bc6f531e1f86a1fbb7318e3ec8f72",
        "PKG_HASH:=78d7cedce42b0101c330de594e94f9851f04db21bc482eee14d30432de4dfadf",
    )
    write_text(init_path, text)
    write_text(makefile_path, makefile)


if __name__ == "__main__":
    main()
