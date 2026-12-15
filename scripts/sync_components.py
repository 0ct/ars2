#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit


STRATEGIES = {"overlay", "strict-patch", "exclusion", "feed"}


class PreflightError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def safe_path(root, value):
    pure = PurePosixPath(value)
    native = Path(value)
    if pure.is_absolute() or native.is_absolute() or native.drive or ".." in pure.parts or ".." in native.parts:
        raise ValueError(f"unsafe component path: {value!r}")
    return root / pure


def feed_fields(component):
    values = []
    for field in ("feed", "package"):
        value = component.get(field)
        if not isinstance(value, str) or not value:
            raise ValueError(f"feed component has invalid {field}: {component['id']}")
        safe_path(Path(), value)
        if PurePosixPath(value).parts != (value,) or Path(value).parts != (value,):
            raise ValueError(f"feed component has invalid {field}: {component['id']}")
        values.append(value)
    return values


def locked_feed_commit(root, name):
    try:
        lock = json.loads((root / "upstream.lock").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    for feed in lock.get("feeds", []):
        if feed.get("name") == name:
            commit = feed.get("commit")
            return commit if isinstance(commit, str) and commit else None
    return None


def is_executable(path, executable_modes=None):
    if executable_modes is not None and path in executable_modes:
        return executable_modes[path]
    return bool(path.stat().st_mode & 0o111)


def hash_path(path, include_mode=False, executable_modes=None):
    digest = hashlib.sha256()
    if path.is_symlink():
        digest.update(os.readlink(path).encode("utf-8"))
    elif path.is_file():
        if include_mode:
            digest.update(b"executable\0" if is_executable(path, executable_modes) else b"plain\0")
        digest.update(path.read_bytes())
    elif path.is_dir():
        for item in sorted(path.rglob("*")):
            if item.is_symlink():
                relative = item.relative_to(path).as_posix()
                digest.update(relative.encode("utf-8") + b"\0")
                digest.update(os.readlink(item).encode("utf-8"))
            elif item.is_file():
                relative = item.relative_to(path).as_posix()
                digest.update(relative.encode("utf-8") + b"\0")
                if include_mode:
                    digest.update(b"executable\0" if is_executable(item, executable_modes) else b"plain\0")
                digest.update(item.read_bytes())
    return digest.hexdigest()


def validate_lifecycle(root, component):
    identifier = component["id"]
    lifecycle = component.get("lifecycle")
    if not isinstance(lifecycle, dict):
        raise PreflightError("input_error", f"strict-patch component is missing lifecycle: {identifier}")
    for field in ("reason", "verify", "remove_when", "upstream_pr"):
        if field not in lifecycle:
            raise PreflightError("input_error", f"lifecycle is missing {field}: {identifier}")
    for field in ("reason", "remove_when"):
        if not isinstance(lifecycle[field], str) or not lifecycle[field].strip():
            raise PreflightError("input_error", f"lifecycle has invalid {field}: {identifier}")

    verify = lifecycle["verify"]
    if not isinstance(verify, str) or not verify:
        raise PreflightError("input_error", f"lifecycle has invalid verify: {identifier}")
    try:
        test_path = safe_path(root, verify)
    except ValueError as error:
        raise PreflightError("input_error", f"unsafe lifecycle verify for {identifier}: {verify!r}") from error
    pure = PurePosixPath(verify)
    if len(pure.parts) != 2 or pure.parts[0] != "tests" or not pure.name.startswith("test_") or pure.suffix != ".py":
        raise PreflightError("input_error", f"lifecycle verify must be a tests/test_*.py path: {identifier}")
    try:
        test_path.resolve().relative_to(root.resolve())
    except ValueError as error:
        raise PreflightError("input_error", f"lifecycle verify escapes ARS2 root for {identifier}: {verify!r}") from error
    if not test_path.is_file():
        raise PreflightError("input_error", f"lifecycle verify does not exist for {identifier}: {verify}")

    upstream_pr = lifecycle["upstream_pr"]
    if upstream_pr is not None:
        try:
            parsed = urlsplit(upstream_pr) if isinstance(upstream_pr, str) else None
        except ValueError as error:
            raise PreflightError("input_error", f"lifecycle has invalid upstream_pr: {identifier}") from error
        if (
            parsed is None
            or not upstream_pr.strip()
            or any(character.isspace() for character in upstream_pr)
            or parsed.scheme.lower() != "https"
            or not parsed.netloc
            or parsed.hostname is None
        ):
            raise PreflightError("input_error", f"lifecycle has invalid upstream_pr: {identifier}")


def validate(root, tree, final=False):
    manifest = json.loads((root / "components.json").read_text(encoding="utf-8"))
    if manifest.get("schema") != 1 or not isinstance(manifest.get("components"), list):
        raise ValueError("invalid components manifest")
    report = {"schema": 1, "status": "PASS", "components": [], "failures": []}
    ids = set()
    for component in manifest["components"]:
        identifier = component.get("id")
        strategy = component.get("strategy")
        if not identifier or identifier in ids or strategy not in STRATEGIES:
            raise ValueError(f"invalid or duplicate component: {identifier!r}")
        ids.add(identifier)
        if strategy == "strict-patch":
            validate_lifecycle(root, component)
        upstream = safe_path(tree, component["upstream"])
        entry = {"id": identifier, "strategy": strategy}
        if strategy == "feed":
            feed, package = feed_fields(component)
            commit = locked_feed_commit(root, feed)
            entry.update({"feed": feed, "package": package, "feed_commit": commit})
            if commit is None:
                report["failures"].append(f"missing locked feed commit for {identifier}: {feed}")
            integrated_relative = PurePosixPath("package") / "feeds" / feed / package
            integrated = safe_path(tree, integrated_relative.as_posix())
            entry["integrated"] = integrated_relative.as_posix()
            if not os.path.lexists(integrated):
                report["failures"].append(f"missing integrated feed package for {identifier}: {integrated_relative}")
            else:
                entry["integrated_sha256"] = hash_path(integrated)
        else:
            local = safe_path(root, component["local"])
            if not os.path.lexists(local):
                report["failures"].append(f"missing local component source: {component['local']}")
            else:
                entry["local_sha256"] = hash_path(local)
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
    if report["failures"]:
        report["status"] = "FAIL"
    return report


def node_kind(path):
    if not os.path.lexists(path):
        return None
    if path.is_symlink():
        return "symlink"
    if path.is_file():
        return "file"
    if path.is_dir():
        return "directory"
    return "other"


def node_content(path, kind, include_mode=False, executable_modes=None):
    if kind == "file":
        content = path.read_bytes()
        if include_mode:
            mode = b"executable\0" if is_executable(path, executable_modes) else b"plain\0"
            return mode + content
        return content
    if kind == "symlink":
        return os.readlink(path).encode("utf-8")
    return None


def record_whole_path(path, relative, change, record):
    if node_kind(path) == "directory":
        children = sorted(path.iterdir(), key=lambda item: item.name)
        if not children:
            record(relative, change)
        for child in children:
            record_whole_path(child, f"{relative}/{child.name}", change, record)
    else:
        record(relative, change)


def compare_path(base, candidate, relative, record, include_mode=False, executable_modes=None):
    base_kind = node_kind(base)
    candidate_kind = node_kind(candidate)
    if base_kind is None and candidate_kind is None:
        return
    if base_kind == candidate_kind == "directory":
        names = sorted({item.name for item in base.iterdir()} | {item.name for item in candidate.iterdir()})
        for name in names:
            compare_path(
                base / name,
                candidate / name,
                f"{relative}/{name}",
                record,
                include_mode,
                executable_modes,
            )
        return
    if base_kind is None or candidate_kind is None:
        record_whole_path(
            candidate if base_kind is None else base,
            relative,
            "added" if base_kind is None else "deleted",
            record,
        )
        return
    if base_kind != candidate_kind:
        record(relative, "type_changed")
    else:
        base_modes = executable_modes[0] if executable_modes else None
        candidate_modes = executable_modes[1] if executable_modes else None
        if node_content(base, base_kind, include_mode, base_modes) != node_content(
            candidate, candidate_kind, include_mode, candidate_modes
        ):
            record(relative, "modified")


def git_read(path, *arguments):
    environment = os.environ.copy()
    environment["GIT_OPTIONAL_LOCKS"] = "0"
    return subprocess.run(
        ["git", "-C", str(path), *arguments],
        capture_output=True,
        text=True,
        env=environment,
    )


def git_commit(path, description, declared_paths):
    top = git_read(path, "rev-parse", "--show-toplevel")
    if top.returncode or Path(top.stdout.strip()).resolve() != path.resolve():
        raise PreflightError("provenance_error", f"cannot establish {description} repository at {path}")
    head = git_read(path, "rev-parse", "--verify", "HEAD")
    commit = head.stdout.strip()
    if head.returncode or not commit:
        raise PreflightError("provenance_error", f"cannot resolve {description} commit at {path}")
    if declared_paths:
        status = git_read(path, "status", "--porcelain=v1", "--untracked-files=all", "--", *declared_paths)
        if status.returncode:
            raise PreflightError("provenance_error", f"cannot inspect {description} pristine state at {path}")
        if status.stdout:
            raise PreflightError("provenance_error", f"{description} has uncommitted changes in declared paths")
    return commit


def commit_identity(tree, declared_paths):
    identity = {"source": git_commit(tree, "main tree", declared_paths["source"]), "feeds": {}}
    for name in sorted(declared_paths["feeds"]):
        identity["feeds"][name] = git_commit(
            tree / "feeds" / name,
            f"{name} feed",
            declared_paths["feeds"][name],
        )
    return identity


def git_executable_modes(repositories):
    modes = {}
    for repository, declared_paths in repositories:
        if not declared_paths:
            continue
        result = git_read(repository, "ls-files", "--stage", "-z", "--", *declared_paths)
        if result.returncode:
            raise PreflightError("provenance_error", f"cannot inspect executable modes at {repository}")
        for record in result.stdout.split("\0"):
            if not record:
                continue
            metadata, relative = record.split("\t", 1)
            modes[repository / PurePosixPath(relative)] = metadata.split()[0] == "100755"
    return modes


def input_executable_modes(tree, declared_paths):
    repositories = [(tree, declared_paths["source"])]
    repositories.extend(
        (tree / "feeds" / name, paths) for name, paths in sorted(declared_paths["feeds"].items())
    )
    return git_executable_modes(repositories)


def local_provenance(root, manifest_bytes, local_paths):
    provenance = {
        "commit": None,
        "dirty": None,
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
    }
    top = git_read(root, "rev-parse", "--show-toplevel")
    if top.returncode or Path(top.stdout.strip()).resolve() != root:
        return provenance, {}
    head = git_read(root, "rev-parse", "--verify", "HEAD")
    if head.returncode == 0 and head.stdout.strip():
        provenance["commit"] = head.stdout.strip()
    status = git_read(root, "status", "--porcelain=v1", "--untracked-files=all")
    if status.returncode:
        raise PreflightError("provenance_error", f"cannot inspect local ARS2 repository state at {root}")
    provenance["dirty"] = bool(status.stdout)
    return provenance, {}


def validate_patch_args(component):
    arguments = component.get("patch_args")
    if not isinstance(arguments, list) or not arguments or not all(isinstance(value, str) for value in arguments):
        raise PreflightError("input_error", f"strict-patch component has invalid patch_args: {component['id']}")
    for value in arguments:
        try:
            safe_path(Path(), value)
        except ValueError as error:
            raise PreflightError("input_error", f"unsafe patch_args for {component['id']}: {value!r}") from error
    return arguments


def normalize_patch_output(output, copy_root, upstream, root):
    replacements = {
        str(copy_root): upstream,
        str(copy_root).replace("\\", "/"): upstream,
        str(root): "<ars2>",
        str(root).replace("\\", "/"): "<ars2>",
    }
    for old, new in replacements.items():
        output = output.replace(old, new)
    return output.replace("\\", "/").strip()


def run_strict_patch(root, candidate, component):
    identifier = component["id"]
    upstream = component["upstream"]
    arguments = validate_patch_args(component)
    with tempfile.TemporaryDirectory(prefix="ars2-preflight-") as temporary:
        temporary = Path(temporary)
        copy_root = temporary / PurePosixPath(upstream).name
        source = safe_path(candidate, upstream)
        if source.is_dir():
            shutil.copytree(source, copy_root)
        else:
            copy_root.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, copy_root)
        resolved_root = copy_root.resolve()
        command_arguments = []
        for value in arguments:
            argument = safe_path(copy_root, value)
            try:
                argument.resolve().relative_to(resolved_root)
            except ValueError as error:
                raise PreflightError("input_error", f"patch_args escape upstream root for {identifier}: {value!r}") from error
            command_arguments.append(str(argument))
        result = subprocess.run(
            [sys.executable, str(safe_path(root, component["local"])), *command_arguments],
            cwd=copy_root,
            capture_output=True,
            text=True,
        )
        check = {
            "kind": "strict_patch",
            "component_id": identifier,
            "status": "PASS" if result.returncode == 0 else "FAIL",
            "exit_code": result.returncode,
        }
        if result.returncode == 0:
            return check, None
        output = "\n".join(part for part in (result.stdout.strip(), result.stderr.strip()) if part)
        message = normalize_patch_output(output, copy_root, upstream, root)
        failure = {
            "code": "strict_patch_rejected",
            "component_id": identifier,
            "path": upstream,
            "message": message or f"strict patch exited with {result.returncode}",
        }
        return check, failure


def empty_preflight_report():
    return {
        "schema": 1,
        "status": "PASS",
        "base_commit": None,
        "candidate_commit": None,
        "ars2": {"commit": None, "dirty": None, "manifest_sha256": None},
        "changed_files": [],
        "component_results": [],
        "checks": [],
        "failures": [],
    }


def preflight_error_report(code, message):
    report = empty_preflight_report()
    report["status"] = "ERROR"
    report["failures"].append({
        "code": code,
        "component_id": None,
        "path": None,
        "message": message,
    })
    return report


def preflight(root, base_tree, candidate_tree):
    root = root.resolve()
    base_tree = base_tree.resolve()
    candidate_tree = candidate_tree.resolve()
    if not base_tree.is_dir() or not candidate_tree.is_dir():
        raise PreflightError("input_error", "base-tree and candidate-tree must be directories")
    manifest_bytes = (root / "components.json").read_bytes()
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    if manifest.get("schema") != 1 or not isinstance(manifest.get("components"), list):
        raise PreflightError("input_error", "invalid components manifest")
    ids = set()
    declared_paths = {"source": [], "feeds": {}}
    feed_components = {}
    for component in manifest["components"]:
        identifier = component.get("id")
        if not identifier or identifier in ids or component.get("strategy") not in STRATEGIES:
            raise PreflightError("input_error", f"invalid or duplicate component: {identifier!r}")
        ids.add(identifier)
        if component["strategy"] == "strict-patch":
            validate_lifecycle(root, component)
        if component["strategy"] == "feed":
            feed, package = feed_fields(component)
            feed_components[identifier] = (feed, package, locked_feed_commit(root, feed))
        else:
            safe_path(root, component["local"])
        upstream = PurePosixPath(component["upstream"])
        safe_path(candidate_tree, component["upstream"])
        if component["strategy"] == "strict-patch":
            validate_patch_args(component)
        if len(upstream.parts) > 1 and upstream.parts[0] == "feeds":
            name = upstream.parts[1]
            declared_paths["feeds"].setdefault(name, []).append(PurePosixPath(*upstream.parts[2:]))
        else:
            declared_paths["source"].append(upstream)

    report = empty_preflight_report()
    for identifier, (feed, package, commit) in feed_components.items():
        if commit is None:
            report["failures"].append({
                "code": "missing_feed_lock",
                "component_id": identifier,
                "path": "upstream.lock",
                "message": f"feed has no locked commit: {feed}",
            })
    report["ars2"], local_modes = local_provenance(
        root,
        manifest_bytes,
        [component["local"] for component in manifest["components"] if component["strategy"] != "feed"],
    )
    report["base_commit"] = commit_identity(base_tree, declared_paths)
    report["candidate_commit"] = commit_identity(candidate_tree, declared_paths)
    base_modes = input_executable_modes(base_tree, declared_paths)
    candidate_modes = input_executable_modes(candidate_tree, declared_paths)
    changes = {}
    changed_components = set()

    for component in manifest["components"]:
        identifier = component["id"]
        upstream = component["upstream"]

        def record(relative, change):
            entry = changes.setdefault(relative, {"change": change, "component_ids": set()})
            if entry["change"] != change:
                raise PreflightError("input_error", f"inconsistent change mapping at {relative}")
            entry["component_ids"].add(identifier)
            changed_components.add(identifier)

        compare_path(
            safe_path(base_tree, upstream),
            safe_path(candidate_tree, upstream),
            upstream,
            record,
            include_mode=True,
            executable_modes=(base_modes, candidate_modes),
        )
        local = safe_path(root, component["local"]) if component["strategy"] != "feed" else None
        base = safe_path(base_tree, upstream)
        candidate = safe_path(candidate_tree, upstream)
        result = {
            "id": identifier,
            "strategy": component["strategy"],
            "changed": False,
            "local_sha256": hash_path(local, include_mode=True, executable_modes=local_modes)
            if local is not None and os.path.lexists(local)
            else None,
            "base_sha256": hash_path(base, include_mode=True, executable_modes=base_modes)
            if os.path.lexists(base)
            else None,
            "candidate_sha256": hash_path(candidate, include_mode=True, executable_modes=candidate_modes)
            if os.path.lexists(candidate)
            else None,
            "status": "PASS",
        }
        if component["strategy"] == "feed":
            feed, package, commit = feed_components[identifier]
            result.update({"feed": feed, "package": package, "feed_commit": commit})
            if commit is None:
                result["status"] = "FAIL"
        elif not os.path.lexists(local):
            result["status"] = "FAIL"
            report["failures"].append({
                "code": "missing_local_source",
                "component_id": identifier,
                "path": component["local"],
                "message": f"local component source is missing: {component['local']}",
            })
        candidate_present = os.path.lexists(candidate)
        if not candidate_present and not component.get("allow_upstream_missing", False):
            result["status"] = "FAIL"
            report["failures"].append({
                "code": "missing_required_upstream",
                "component_id": identifier,
                "path": upstream,
                "message": f"required candidate upstream path is missing: {upstream}",
            })
        report["component_results"].append(result)

    for relative in sorted(changes):
        entry = changes[relative]
        report["changed_files"].append({
            "path": relative,
            "change": entry["change"],
            "component_ids": sorted(entry["component_ids"]),
        })
    for result in report["component_results"]:
        result["changed"] = result["id"] in changed_components

    for component, result in zip(manifest["components"], report["component_results"]):
        if component["strategy"] != "strict-patch":
            continue
        if result["status"] != "PASS":
            report["checks"].append({
                "kind": "strict_patch",
                "component_id": component["id"],
                "status": "SKIP",
                "exit_code": None,
            })
            continue
        check, failure = run_strict_patch(root, candidate_tree, component)
        report["checks"].append(check)
        if failure:
            result["status"] = "FAIL"
            report["failures"].append(failure)
    if report["failures"]:
        report["status"] = "FAIL"
    return report


def render_preflight(report, output=None):
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    encoded = rendered.encode("utf-8")
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(encoded)
    sys.stdout.buffer.write(encoded)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--tree", type=Path)
    parser.add_argument("--base-tree", type=Path)
    parser.add_argument("--candidate-tree", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    if args.preflight:
        write_output = True
        try:
            if not args.base_tree or not args.candidate_tree:
                raise PreflightError("input_error", "--base-tree and --candidate-tree are required with --preflight")
            if args.output:
                for tree in (root, args.base_tree, args.candidate_tree):
                    try:
                        args.output.resolve().relative_to(tree.resolve())
                    except ValueError:
                        continue
                    write_output = False
                    raise PreflightError("input_error", "--output must be outside the read-only input trees and ARS2 root")
            report = preflight(root, args.base_tree, args.candidate_tree)
        except PreflightError as error:
            report = preflight_error_report(error.code, str(error))
        except (OSError, ValueError, KeyError, TypeError) as error:
            report = preflight_error_report("input_error", str(error))
        try:
            render_preflight(report, args.output if write_output else None)
        except OSError as error:
            report = preflight_error_report("output_error", str(error))
            render_preflight(report)
        if report["status"] == "ERROR":
            raise SystemExit(2)
        if report["status"] == "FAIL":
            raise SystemExit(1)
        return
    tree = (args.tree or Path(os.environ.get("ISTOREOS") or root / ".build" / "istoreos")).resolve()
    report = validate(root, tree, args.final)
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    if report["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
