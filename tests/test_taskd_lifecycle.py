import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "scripts-mac/patch_ars2_taskd.py"
ORIGINAL = '''#!/bin/sh /etc/rc.common

USE_PROCD=1
START=49

extra_command "task_add" "<task_id> <task_cmd> [<time_wait>] Add and run a task"
extra_command "task_del" "<task_id> Stop and delete task"

_task_add() {
\tlocal task_id="${1}"
\tlocal task_cmd="${2}"
\tlocal time_wait="${3}"
\t> "/var/log/tasks/$task_id.log"
\tprocd_open_instance "$task_id"
\tprocd_set_param data start=`date +'%s'` time_wait="$time_wait"
\tprocd_set_param command sh -c "exec /usr/libexec/taskd '$task_id' \\"\\$0\\"" "$task_cmd"
\tprocd_set_param stderr 1
\tprocd_close_instance
}

task_add() {
\tlocal task_id="${1}"
\tlocal task_cmd="${2}"
\tlocal time_wait="${3}"
\t[ -z "$task_id" -o -z "$task_cmd" ] && return 127

\tif service_running "$task_id"; then
\t\techo "already running" >&2
\t\treturn 1
\tfi
\tif ! mkdir -p /var/log/tasks; then
\t\techo "create /var/log/tasks failed!" >&2
\t\treturn 1
\tfi
\trc_procd _task_add "$task_id" "$task_cmd" "$time_wait"
\treturn 0
}
'''
SHELL_PRELUDE = r'''
extra_command() { :; }
. "$1"
mkdir() { return 0; }
'''


class ARS2TaskdLifecycleTest(unittest.TestCase):
    def patch_init(self, directory):
        init = Path(directory) / "tasks.init"
        init.write_text(ORIGINAL, encoding="utf-8")
        subprocess.run([sys.executable, str(PATCH), str(init)], check=True)
        return init

    def run_init(self, init, body, env=None):
        environment = dict(os.environ)
        if env:
            environment.update(env)
        return subprocess.run(
            ["sh", "-s", str(init)],
            input=SHELL_PRELUDE + body,
            text=True,
            env=environment,
            capture_output=True,
            timeout=10,
        )

    def test_procd_registration_failure_is_returned_to_the_caller(self):
        body = r'''
rc_procd() { echo "mock procd registration failed" >&2; return 42; }
service_running() { return 1; }
task_add demo true
rc=$?
echo "task_add observed_rc=$rc expected_rc=42"
[ "$rc" -eq 42 ]
'''
        with tempfile.TemporaryDirectory() as temporary:
            init = self.patch_init(temporary)
            result = self.run_init(init, body)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("task_add observed_rc=42 expected_rc=42", result.stdout)

    def test_duplicate_start_does_not_register_another_instance(self):
        body = r'''
service_running() { [ -f "$STATE" ]; }
rc_procd() { echo called >> "$CALLS"; : > "$STATE"; }
task_add demo true || exit 1
if task_add demo true; then
	echo "duplicate task was accepted"
	exit 1
fi
calls=$(wc -l < "$CALLS")
echo "duplicate start registrations=$calls expected=1"
[ "$calls" -eq 1 ]
'''
        with tempfile.TemporaryDirectory() as temporary:
            init = self.patch_init(temporary)
            result = self.run_init(
                init,
                body,
                {
                    "STATE": str(Path(temporary) / "running"),
                    "CALLS": str(Path(temporary) / "calls"),
                },
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("already running", result.stderr)

    def test_stopped_task_can_be_started_again(self):
        body = r'''
service_running() { [ -f "$STATE" ]; }
rc_procd() { echo called >> "$CALLS"; : > "$STATE"; }
task_add demo true || exit 1
rm -f "$STATE"
task_add demo true || exit 1
calls=$(wc -l < "$CALLS")
echo "registrations after stop=$calls expected=2"
[ "$calls" -eq 2 ]
'''
        with tempfile.TemporaryDirectory() as temporary:
            init = self.patch_init(temporary)
            result = self.run_init(
                init,
                body,
                {
                    "STATE": str(Path(temporary) / "running"),
                    "CALLS": str(Path(temporary) / "calls"),
                },
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_patch_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            init = self.patch_init(temporary)
            first = init.read_text(encoding="utf-8")
            subprocess.run([sys.executable, str(PATCH), str(init)], check=True)
            self.assertEqual(init.read_text(encoding="utf-8"), first)


if __name__ == "__main__":
    unittest.main()
