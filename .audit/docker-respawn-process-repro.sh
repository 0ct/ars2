#!/bin/sh
set -u

init=$1
tmp=$(mktemp -d .cache/service-lifecycle/docker-process.XXXXXX) || exit 1
attempts="$tmp/attempts"
child_file="$tmp/child.pid"
export attempts child_file
supervisor=
child=

cleanup() {
	[ ! -s "$child_file" ] || child=$(command cat "$child_file")
	[ -z "$child" ] || kill -KILL "$child" 2>/dev/null || true
	[ -z "$supervisor" ] || kill -KILL "$supervisor" 2>/dev/null || true
	rm -rf "$tmp"
}
trap cleanup EXIT INT TERM

extra_command() { :; }
cat() {
	if [ "$1" = /proc/sys/fs/nr_open ]; then
		echo 1024
	else
		command cat "$@"
	fi
}
. "$init"
ars2_storage_ready() { return 0; }
process_config() { DOCKERD_CONF=""; }
procd_open_instance() { :; }
procd_set_param() {
	[ "$1" != respawn ] || respawn=1
}
procd_close_instance() {
	(
		while :; do
			sh -c '
				echo $$ > "$child_file"
				echo started >> "$attempts"
				exec sleep 30
			' &
			child=$!
			echo "$child" > "$child_file"
			wait "$child" 2>/dev/null
			[ "${respawn:-0}" = 1 ] || break
			[ "$(wc -l < "$attempts")" -lt 2 ] || break
		done
	) &
	supervisor=$!
}

respawn=0
start_service
i=0
while [ ! -s "$child_file" ] && [ "$i" -lt 50 ]; do
	sleep 0.1
	i=$((i + 1))
done
[ -s "$child_file" ] || { echo "first dockerd process did not start"; exit 1; }
child=$(cat "$child_file")
kill -KILL "$child"
i=0
while [ "$(wc -l < "$attempts")" -lt 2 ] && [ "$i" -lt 50 ]; do
	sleep 0.1
	i=$((i + 1))
done
observed=$(wc -l < "$attempts")
echo "dockerd attempts after SIGKILL=$observed expected=2"
[ "$observed" -eq 2 ]
