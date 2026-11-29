#!/usr/bin/env python3
import json
import subprocess
from pathlib import Path


def remote_head(repository, reference="HEAD"):
    output = subprocess.check_output(
        ["git", "ls-remote", repository, reference], text=True
    )
    if not output.strip():
        raise SystemExit(f"remote reference not found: {repository} {reference}")
    return output.split()[0]


def main():
    path = Path(__file__).resolve().parent.parent / "upstream.lock"
    original = path.read_text()
    lock = json.loads(original)
    source = lock["source"]
    source["commit"] = remote_head(
        source["repository"], f"refs/heads/{source['branch']}"
    )
    for feed in lock["feeds"]:
        feed["commit"] = remote_head(feed["repository"])
    updated = json.dumps(lock, indent=2, ensure_ascii=False) + "\n"
    if updated != original:
        path.write_text(updated)
        print("upstream.lock updated")
    else:
        print("upstream.lock already current")


if __name__ == "__main__":
    main()
