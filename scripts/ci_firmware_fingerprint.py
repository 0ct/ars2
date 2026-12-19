#!/usr/bin/env python3
import argparse
import hashlib
import importlib.util
import json
import os
import stat
import subprocess
from pathlib import Path, PurePosixPath


SCHEMA = 2
EXCLUDED_PREFIXES = ("scripts-windows/", "tests/", "tools/ars2-cli/")
EXCLUDED_FILES = {".github/workflows/upstream.yml"}
PROFILE_SPEC = importlib.util.spec_from_file_location(
    "build_profile", Path(__file__).with_name("build_profile.py")
)
PROFILE = importlib.util.module_from_spec(PROFILE_SPEC)
PROFILE_SPEC.loader.exec_module(PROFILE)


def is_firmware_input(path):
    return (
        path not in EXCLUDED_FILES
        and not path.endswith(".md")
        and not path.startswith(EXCLUDED_PREFIXES)
    )


def tracked_inputs(root):
    output = subprocess.check_output(["git", "ls-files", "-s", "-z"], cwd=root)
    entries = []
    for record in output.split(b"\0"):
        if not record:
            continue
        metadata, raw_path = record.split(b"\t", 1)
        path = raw_path.decode("utf-8")
        pure = PurePosixPath(path)
        if pure.is_absolute() or ".." in pure.parts:
            raise SystemExit(f"unsafe tracked path: {path!r}")
        mode = metadata.split(b" ", 1)[0].decode("ascii")
        if is_firmware_input(path):
            entries.append((path, mode))
    return sorted(entries)


def fingerprint_files(root, entries, signing_mode, runner_identity="unknown", profile="pure"):
    if signing_mode not in {"ephemeral", "persistent"}:
        raise ValueError("invalid signing mode")
    if profile not in {"pure", "proxy-bundles"}:
        raise ValueError("invalid firmware profile")
    digest = hashlib.sha256()
    digest.update(b"ARS2 firmware fingerprint\0")
    digest.update(str(SCHEMA).encode("ascii") + b"\0")
    digest.update(signing_mode.encode("ascii") + b"\0")
    digest.update(profile.encode("ascii") + b"\0")
    digest.update(runner_identity.encode("utf-8") + b"\0")
    for path, mode in entries:
        source = root / PurePosixPath(path)
        info = os.lstat(source)
        if stat.S_ISLNK(info.st_mode):
            data = os.readlink(source).encode("utf-8")
        elif stat.S_ISREG(info.st_mode):
            data = source.read_bytes()
        else:
            raise SystemExit(f"unsupported firmware input type: {path}")
        digest.update(mode.encode("ascii") + b"\0")
        digest.update(path.encode("utf-8") + b"\0")
        digest.update(str(len(data)).encode("ascii") + b"\0")
        digest.update(data + b"\0")
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--signing-mode", choices=("ephemeral", "persistent"))
    parser.add_argument("--profile", choices=("pure", "proxy-bundles"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--github-output", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    signing_mode = args.signing_mode or (
        "persistent"
        if os.environ.get("ARS2_HAS_PERSISTENT_SIGNING_KEY", "").lower() == "true"
        else "ephemeral"
    )
    entries = tracked_inputs(root)
    runner_identity = "|".join(
        (
            os.environ.get("RUNNER_OS", "unknown"),
            os.environ.get("RUNNER_ARCH", "unknown"),
            os.environ.get("ImageVersion", "unknown"),
        )
    )
    profile = args.profile or PROFILE.selected_profile()
    digest = fingerprint_files(root, entries, signing_mode, runner_identity, profile)
    result = {
        "schema": SCHEMA,
        "sha256": digest,
        "signing_mode": signing_mode,
        "profile": profile,
        "runner_identity": runner_identity,
        "file_count": len(entries),
    }
    rendered = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as output:
            output.write(f"sha256={digest}\n")
    print(rendered, end="")


if __name__ == "__main__":
    main()
