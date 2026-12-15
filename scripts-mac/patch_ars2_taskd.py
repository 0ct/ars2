#!/usr/bin/env python3
import sys
from pathlib import Path


path = Path(sys.argv[1])
text = path.read_text()
old = '''\trc_procd _task_add "$task_id" "$task_cmd" "$time_wait"
\treturn 0'''
new = '''\trc_procd _task_add "$task_id" "$task_cmd" "$time_wait"'''
if old in text:
    if text.count(old) != 1:
        raise SystemExit(f"unexpected taskd task_add content in {path}")
    path.write_text(text.replace(old, new, 1))
elif new not in text:
    raise SystemExit(f"taskd task_add patch did not apply to {path}")
