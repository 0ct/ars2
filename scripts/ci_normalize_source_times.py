#!/usr/bin/env python3
import argparse
import os
import subprocess
from pathlib import Path


EXCLUDED_DIRECTORIES = {".git", "bin", "build_dir", "dl", "staging_dir", "tmp"}


def normalize_tree(root, epoch):
    if epoch < 0:
        raise ValueError("epoch must be non-negative")
    normalized = 0
    for directory, subdirectories, files in os.walk(root):
        excluded = EXCLUDED_DIRECTORIES if Path(directory) == root else {".git"}
        subdirectories[:] = sorted(name for name in subdirectories if name not in excluded)
        for name in sorted(files):
            path = Path(directory) / name
            if path.is_symlink() or not path.is_file():
                continue
            os.utime(path, (epoch, epoch))
            normalized += 1
    return normalized


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tree", nargs="?", type=Path, default=Path(".build/istoreos"))
    parser.add_argument("--epoch", type=int)
    args = parser.parse_args()
    root = args.tree.resolve()
    epoch = args.epoch
    if epoch is None:
        epoch = int(
            subprocess.check_output(
                ["git", "-C", str(root), "show", "-s", "--format=%ct", "HEAD"],
                text=True,
            ).strip()
        )
    normalized = normalize_tree(root, epoch)
    print(f"Normalized {normalized} source files to {epoch} in {root}")


if __name__ == "__main__":
    main()
