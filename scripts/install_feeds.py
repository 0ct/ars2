#!/usr/bin/env python3

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9+_.-]*")
CONFIG_PACKAGE = re.compile(r"CONFIG_PACKAGE_([A-Za-z0-9][A-Za-z0-9+_.-]*)=([ym])")


def load_manifest(path):
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"invalid JSON in {path}: {error}") from error

    if not isinstance(manifest, dict):
        raise ValueError("feed install manifest must be a JSON object")
    if set(manifest) != {"schema", "selected", "metadata_only"}:
        raise ValueError("feed install manifest requires exactly schema, selected, and metadata_only")
    if type(manifest["schema"]) is not int or manifest["schema"] != 1:
        raise ValueError("feed install manifest schema must be 1")

    for field in ("selected", "metadata_only"):
        packages = manifest[field]
        if not isinstance(packages, list):
            raise ValueError(f"{field} must be an array")
        for package in packages:
            if not isinstance(package, str) or PACKAGE_NAME.fullmatch(package) is None:
                raise ValueError(f"invalid package name in {field}: {package!r}")
        if len(packages) != len(set(packages)):
            raise ValueError(f"duplicate package in {field}")
        if packages != sorted(packages):
            raise ValueError(f"{field} must be sorted")

    overlap = sorted(set(manifest["selected"]).intersection(manifest["metadata_only"]))
    if overlap:
        raise ValueError(f"selected and metadata_only overlap: {', '.join(overlap)}")
    return manifest


def configured_packages(config):
    selected = set()
    for line in config.splitlines():
        match = CONFIG_PACKAGE.fullmatch(line)
        if match:
            selected.add(match.group(1))
    return selected


def available_packages(packageinfo):
    packages = set()
    for line in packageinfo.splitlines():
        if not line.startswith("Package: "):
            continue
        package = line[len("Package: "):].strip()
        if PACKAGE_NAME.fullmatch(package):
            packages.add(package)
    return packages


def check_config(tree, manifest):
    config = (tree / ".config").read_text(encoding="utf-8")
    packageinfo = (tree / "tmp" / ".packageinfo").read_text(encoding="utf-8")
    actual = configured_packages(config).intersection(available_packages(packageinfo))
    expected = set(manifest["selected"])
    missing = sorted(expected - actual)
    unexpected = sorted(actual - expected)
    for package in missing:
        print(f"missing selected package: {package}", file=sys.stderr)
    for package in unexpected:
        print(f"unexpected selected package: {package}", file=sys.stderr)
    if missing or unexpected:
        return 1
    print(f"Feed configuration matches {len(actual)} selected packages.")
    return 0


def install_feeds(tree, manifest):
    packages = manifest["selected"] + manifest["metadata_only"]
    subprocess.run(["./scripts/feeds", "install", *packages], cwd=tree, check=True)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Install the ARS2 feed package manifest")
    parser.add_argument("--tree", type=Path, help="iStoreOS tree (default: ISTOREOS or root/.build/istoreos)")
    parser.add_argument("--manifest", type=Path, default=ROOT / "feed-install.json", help=argparse.SUPPRESS)
    parser.add_argument("--check-config", action="store_true", help="verify selected packages against tree/.config")
    args = parser.parse_args(argv)
    tree = args.tree or Path(os.environ.get("ISTOREOS") or ROOT / ".build" / "istoreos")
    try:
        manifest = load_manifest(args.manifest)
        if args.check_config:
            return check_config(tree, manifest)
        return install_feeds(tree, manifest)
    except subprocess.CalledProcessError as error:
        print(f"feeds install failed with exit status {error.returncode}", file=sys.stderr)
        return error.returncode or 1
    except (OSError, ValueError) as error:
        print(f"install_feeds: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
