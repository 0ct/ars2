#!/usr/bin/env python3
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text()
old = '''start_service() {
\tlocal nofile=$(cat /proc/sys/fs/nr_open)

\tprocess_config'''
new = '''ars2_storage_ready() {
\tlocal data_root target i

\t[ "$(cat /tmp/sysinfo/board_name 2>/dev/null)" = "linkease,ars2" ] || return 0
\tconfig_load dockerd
\tconfig_get data_root globals data_root "/opt/docker/"
\tcase "$data_root" in
\t/mnt/*)
\t\ttarget="${data_root#/mnt/}"
\t\ttarget="/mnt/${target%%/*}"
\t\t;;
\t*)
\t\treturn 0
\t\t;;
\tesac

\tfor i in $(seq 1 45); do
\t\tblock mount
\t\tgrep -q " $target " /proc/mounts && return 0
\t\tsleep 1
\tdone

\tlogger -t dockerd-init -p err "Storage $target is unavailable; refusing to use tmpfs for $data_root"
\treturn 1
}

start_service() {
\tlocal nofile=$(cat /proc/sys/fs/nr_open)

\tars2_storage_ready || return 1
\tprocess_config'''
if old in text:
    if text.count(old) != 1:
        raise SystemExit(f"unexpected dockerd.init content in {path}")
    text = text.replace(old, new, 1)
    path.write_text(text)
elif new not in text:
    raise SystemExit(f"dockerd.init patch did not apply to {path}")

old = '''\tjson_close_object

\tjson_dump > "${DOCKERD_CONF}"'''
new = '''\tjson_close_object

\tif [ "$(cat /tmp/sysinfo/board_name 2>/dev/null)" = "linkease,ars2" ]; then
\t\tjson_add_object "features"
\t\tjson_add_boolean "containerd-snapshotter" 1
\t\tjson_close_object
\tfi

\tjson_dump > "${DOCKERD_CONF}"'''
if old in text:
    if text.count(old) != 1:
        raise SystemExit(f"unexpected dockerd JSON output in {path}")
    text = text.replace(old, new, 1)
    path.write_text(text)
elif new not in text:
    raise SystemExit(f"dockerd JSON patch did not apply to {path}")

old = '''\tprocd_open_instance
\tprocd_set_param stderr 1
\tif [ -z "${DOCKERD_CONF}" ]; then'''
new = '''\tprocd_open_instance
\tprocd_set_param stderr 1
\tprocd_set_param respawn
\tif [ -z "${DOCKERD_CONF}" ]; then'''
if old in text:
    if text.count(old) != 1:
        raise SystemExit(f"unexpected dockerd procd content in {path}")
    text = text.replace(old, new, 1)
    path.write_text(text)
elif new not in text:
    raise SystemExit(f"dockerd respawn patch did not apply to {path}")

if len(sys.argv) > 2:
    fstab_path = Path(sys.argv[2])
    fstab = fstab_path.read_text()
    old_fstab = '''if /etc/init.d/dockerd enabled && [ -f /etc/config/dockerd ]; then
    fstab_add_essential_mountpoint "$(uci -q get dockerd.globals.data_root)"
fi
'''
    new_fstab = '''if /etc/init.d/dockerd enabled && [ -f /etc/config/dockerd ]; then
    [ "$(cat /tmp/sysinfo/board_name 2>/dev/null)" = "linkease,ars2" ] || \\
        fstab_add_essential_mountpoint "$(uci -q get dockerd.globals.data_root)"
fi
'''
    if old_fstab in fstab:
        if fstab.count(old_fstab) != 1:
            raise SystemExit(f"unexpected dockerd fstab content in {fstab_path}")
        fstab_path.write_text(fstab.replace(old_fstab, new_fstab, 1))
    elif new_fstab not in fstab:
        raise SystemExit(f"dockerd fstab patch did not apply to {fstab_path}")
