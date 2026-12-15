#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def run(*args, cwd=None):
    subprocess.run(args, cwd=cwd, check=True)


def main():
    root = Path(__file__).resolve().parent.parent
    lock = json.loads((root / "upstream.lock").read_text())
    destination = Path(os.environ.get("ISTOREOS", root / ".build" / "istoreos"))
    source = lock["source"]

    if (destination / ".git").exists():
        origin = subprocess.check_output(
            ["git", "-C", destination, "remote", "get-url", "origin"], text=True
        ).strip()
        if origin != source["repository"]:
            raise SystemExit("existing iStoreOS tree has a different origin")
        head = subprocess.check_output(
            ["git", "-C", destination, "rev-parse", "HEAD"], text=True
        ).strip()
        if head != source["commit"]:
            raise SystemExit("existing iStoreOS HEAD differs from upstream.lock; use a fresh tree")
    else:
        cache_directories = {"dl", "staging_dir", "build_dir"}
        cache_only = destination.exists() and all(
            path.is_dir() and path.name in cache_directories
            for path in destination.iterdir()
        )
        if destination.exists() and not cache_only:
            raise SystemExit("destination exists but is not a git checkout")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if cache_only:
            with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
                checkout = Path(temporary) / "checkout"
                run(
                    "git",
                    "clone",
                    "--filter=blob:none",
                    "--no-checkout",
                    "--branch",
                    source["branch"],
                    source["repository"],
                    str(checkout),
                )
                shutil.move(str(checkout / ".git"), str(destination / ".git"))
        else:
            run(
                "git",
                "clone",
                "--filter=blob:none",
                "--no-checkout",
                "--branch",
                source["branch"],
                source["repository"],
                str(destination),
            )
        run("git", "-C", destination, "checkout", source["commit"])

    lines = [
        f"src-git {feed['name']} {feed['repository']}^{feed['commit']}\n"
        for feed in lock["feeds"]
    ]
    lines.append(f"src-link ars2 {(root / 'feeds' / 'ars2').as_posix()}\n")
    (destination / "feeds.conf.default").write_text("".join(lines))
    print(f"ARS2 upstream prepared at {destination} ({source['commit']})")


if __name__ == "__main__":
    main()
