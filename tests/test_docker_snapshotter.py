import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "scripts-mac/patch_ars2_docker.py"
ORIGINAL = '''start_service() {
\tlocal nofile=$(cat /proc/sys/fs/nr_open)

\tprocess_config

\tprocd_open_instance
\tprocd_set_param stderr 1
\tif [ -z "${DOCKERD_CONF}" ]; then
\t\tprocd_set_param command /usr/bin/dockerd
\telse
\t\tprocd_set_param command /usr/bin/dockerd --config-file="${DOCKERD_CONF}"
\tfi
\tprocd_set_param limits nofile="${nofile} ${nofile}"
\tprocd_close_instance
}
'''
ORIGINAL += '''\tjson_close_object

\tjson_dump > "${DOCKERD_CONF}"
'''
SHELL_PRELUDE = r'''
extra_command() { :; }
json_close_object() { :; }
json_add_object() { :; }
json_add_boolean() { :; }
json_dump() { :; }
DOCKERD_CONF=/dev/null
cat() {
	case "$1" in
	/proc/sys/fs/nr_open) echo 1024 ;;
	/tmp/sysinfo/board_name) echo linkease,ars2 ;;
	*) command cat "$@" ;;
	esac
}
. "$1"
process_config() { DOCKERD_CONF=""; }
'''
PROCESS_REPRO = r'''
ars2_storage_ready() { return 0; }
procd_open_instance() { :; }
procd_set_param() { [ "$1" != respawn ] || respawn=1; }
procd_close_instance() {
	(
		while :; do
			sh -c '
				echo $$ > "$CHILD_FILE"
				echo started >> "$ATTEMPTS"
				exec sleep 10
			' &
			child=$!
			echo "$child" > "$CHILD_FILE"
			wait "$child" 2>/dev/null
			[ "${respawn:-0}" = 1 ] || break
			[ "$(wc -l < "$ATTEMPTS")" -lt 2 ] || break
		done
	) &
	supervisor=$!
}
cleanup() {
	[ ! -s "$CHILD_FILE" ] || child=$(command cat "$CHILD_FILE")
	[ -z "${child:-}" ] || kill -KILL "$child" 2>/dev/null || true
	[ -z "${supervisor:-}" ] || kill -KILL "$supervisor" 2>/dev/null || true
}
trap cleanup EXIT INT TERM
respawn=0
start_service
i=0
while [ ! -s "$CHILD_FILE" ] && [ "$i" -lt 50 ]; do
	sleep 0.1
	i=$((i + 1))
done
[ -s "$CHILD_FILE" ] || { echo "first dockerd process did not start"; exit 1; }
child=$(command cat "$CHILD_FILE")
kill -KILL "$child"
i=0
while [ "$(wc -l < "$ATTEMPTS")" -lt 2 ] && [ "$i" -lt 50 ]; do
	sleep 0.1
	i=$((i + 1))
done
observed=$(wc -l < "$ATTEMPTS")
echo "dockerd attempts after SIGKILL=$observed expected=2"
[ "$observed" -eq 2 ]
'''


class ARS2DockerSnapshotterTest(unittest.TestCase):
    def patch_init(self, directory):
        init = Path(directory) / "dockerd.init"
        init.write_text(ORIGINAL, encoding="utf-8")
        subprocess.run([sys.executable, str(PATCH), str(init)], check=True)
        return init

    def run_init(self, init, body, env=None):
        environment = dict(os.environ)
        if env:
            environment.update(env)
        output_path = init.parent / "shell-output.txt"
        with output_path.open("w", encoding="utf-8") as output:
            result = subprocess.run(
                ["sh", "-s", str(init)],
                input=SHELL_PRELUDE + body,
                text=True,
                env=environment,
                stdout=output,
                stderr=subprocess.STDOUT,
                timeout=15,
            )
        result.stdout = output_path.read_text(encoding="utf-8")
        result.stderr = ""
        return result

    def test_ars2_enables_existing_containerd_metadata(self):
        with tempfile.TemporaryDirectory() as temporary:
            init = self.patch_init(temporary)
            first = init.read_text(encoding="utf-8")
            self.assertIn("ars2_storage_ready() {", first)
            self.assertIn('json_add_boolean "containerd-snapshotter" 1', first)
            subprocess.run([sys.executable, str(PATCH), str(init)], check=True)
            self.assertEqual(init.read_text(encoding="utf-8"), first)
        self.assertIn('if [ "$(cat /tmp/sysinfo/board_name 2>/dev/null)" = "linkease,ars2" ]', first)
        self.assertIn('json_add_object "features"', first)
        self.assertIn('json_add_boolean "containerd-snapshotter" 1', first)
        self.assertLess(first.index('json_add_object "features"'), first.index('json_dump >'))

    def test_ars2_respawns_dockerd_after_abnormal_exit(self):
        with tempfile.TemporaryDirectory() as temporary:
            init = self.patch_init(temporary)
            result = self.run_init(
                init,
                PROCESS_REPRO,
                {
                    "ATTEMPTS": str(Path(temporary) / "attempts"),
                    "CHILD_FILE": str(Path(temporary) / "child.pid"),
                },
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("dockerd attempts after SIGKILL=2", result.stdout)

    def test_ars2_refuses_to_start_on_an_unmounted_data_root(self):
        body = r'''
config_load() { :; }
config_get() { data_root=/mnt/sda1/docker; }
block() { :; }
grep() { return 1; }
seq() { echo 1; }
sleep() { :; }
logger() { echo "$*" > "$TRACE"; }
procd_open_instance() { echo started > "$STARTED"; }
procd_set_param() { :; }
procd_close_instance() { :; }
if start_service; then
	echo "unmounted data root was accepted"
	exit 1
fi
[ ! -e "$STARTED" ]
'''
        with tempfile.TemporaryDirectory() as temporary:
            init = self.patch_init(temporary)
            result = self.run_init(
                init,
                body,
                {
                    "TRACE": str(Path(temporary) / "trace"),
                    "STARTED": str(Path(temporary) / "started"),
                },
            )
            trace = (Path(temporary) / "trace").read_text(encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("refusing to use tmpfs for /mnt/sda1/docker", trace)

    def test_ars2_starts_after_the_data_root_mount_is_ready(self):
        body = r'''
config_load() { :; }
config_get() { data_root=/mnt/sda1/docker; }
block() { :; }
grep() { [ "$2" = " /mnt/sda1 " ]; }
procd_open_instance() { echo started > "$STARTED"; }
procd_set_param() { :; }
procd_close_instance() { :; }
start_service
[ -f "$STARTED" ]
'''
        with tempfile.TemporaryDirectory() as temporary:
            init = self.patch_init(temporary)
            result = self.run_init(
                init,
                body,
                {"STARTED": str(Path(temporary) / "started")},
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
