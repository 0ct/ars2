#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath


STRATEGIES = {"overlay", "strict-patch", "exclusion"}


def safe_path(root, value):
    pure = PurePosixPath(value)
    if pure.is_absolute() or ".." in pure.parts:
        raise ValueError(f"unsafe component path: {value!r}")
    return root / pure


def hash_path(path):
    digest = hashlib.sha256()
    if path.is_symlink():
        digest.update(os.readlink(path).encode("utf-8"))
    elif path.is_file():
        digest.update(path.read_bytes())
    elif path.is_dir():
        for item in sorted(path.rglob("*")):
            if item.is_dir():
                continue
            relative = item.relative_to(path).as_posix()
            digest.update(relative.encode("utf-8") + b"\0")
            if item.is_symlink():
                digest.update(os.readlink(item).encode("utf-8"))
            elif item.is_file():
                digest.update(item.read_bytes())
    return digest.hexdigest()


def validate(root, tree, final=False, profile="pure"):
    if profile not in {"pure", "proxy-bundles"}:
        raise ValueError(f"unsupported build profile: {profile}")
    manifest = json.loads((root / "components.json").read_text(encoding="utf-8"))
    if manifest.get("schema") != 1 or not isinstance(manifest.get("components"), list):
        raise ValueError("invalid components manifest")
    report = {"schema": 1, "profile": profile, "status": "PASS", "components": [], "failures": []}
    ids = set()
    for component in manifest["components"]:
        identifier = component.get("id")
        strategy = component.get("strategy")
        if not identifier or identifier in ids or strategy not in STRATEGIES:
            raise ValueError(f"invalid or duplicate component: {identifier!r}")
        ids.add(identifier)
        component_profile = component.get("profile")
        if component_profile and component_profile not in {"pure", "proxy-bundles"}:
            report["failures"].append(f"invalid profile for {identifier}: {component_profile}")
        local = safe_path(root, component["local"])
        upstream = safe_path(tree, component["upstream"])
        entry = {"id": identifier, "strategy": strategy}
        if not os.path.lexists(local):
            report["failures"].append(f"missing local component source: {component['local']}")
        else:
            entry["local_sha256"] = hash_path(local)
        if component_profile and component_profile != profile:
            entry.update({"profile": component_profile, "status": "excluded"})
            report["components"].append(entry)
            continue
        if not os.path.lexists(upstream):
            entry["upstream"] = "absent"
            if not component.get("allow_upstream_missing", False):
                report["failures"].append(f"missing upstream path for {identifier}: {component['upstream']}")
        else:
            entry["upstream"] = "present"
            entry["upstream_sha256"] = hash_path(upstream)
        report["components"].append(entry)
    if final:
        for value in manifest.get("required_integrated", []):
            if not os.path.lexists(safe_path(tree, value)):
                report["failures"].append(f"required integrated path is absent: {value}")
        for value in manifest.get("forbidden_integrated", []):
            if os.path.lexists(safe_path(tree, value)):
                report["failures"].append(f"forbidden integrated path is present: {value}")
        for selected_profile, paths in manifest.get("profile_paths", {}).items():
            if selected_profile not in {"all", "pure", "proxy-bundles"}:
                report["failures"].append(f"invalid profile path group: {selected_profile}")
                continue
            if selected_profile not in {"all", profile}:
                continue
            for value in paths.get("required", []):
                if not os.path.lexists(safe_path(tree, value)):
                    report["failures"].append(f"required {selected_profile} path is absent: {value}")
            for value in paths.get("forbidden", []):
                if os.path.lexists(safe_path(tree, value)):
                    report["failures"].append(f"forbidden {selected_profile} path is present: {value}")
    if report["failures"]:
        report["status"] = "FAIL"
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--profile", choices=("pure", "proxy-bundles"), default="pure")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--tree", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    tree = (args.tree or root / ".build/istoreos").resolve()
    report = validate(root, tree, args.final, args.profile)
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    if report["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
