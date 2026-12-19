#!/usr/bin/env python3
import hashlib
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ACCEPTANCE = ROOT / "install-acceptance.json"
REQUIRED_PATHS = {"istore", "run-script", "apk-install-upgrade"}


def validate_acceptance(path=ACCEPTANCE):
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot read installation acceptance record: {error}") from error
    if not isinstance(document, dict):
        raise ValueError("installation acceptance record must be an object")
    if type(document.get("schema")) is not int or document["schema"] != 1:
        raise ValueError("installation acceptance schema must be 1")
    paths = document.get("paths")
    if not isinstance(paths, dict) or set(paths) != REQUIRED_PATHS:
        raise ValueError("installation acceptance must record exactly iStore, run-script, and apk-install-upgrade")

    failures = []
    for name in sorted(REQUIRED_PATHS):
        entry = paths[name]
        if not isinstance(entry, dict):
            failures.append(f"{name}: record must be an object")
            continue
        evidence = entry.get("evidence")
        expected_hash = entry.get("sha256")
        if entry.get("status") != "PASS":
            failures.append(f"{name}: status is not PASS")
        if not isinstance(evidence, str) or not evidence.strip():
            failures.append(f"{name}: evidence path is missing")
        if not isinstance(expected_hash, str) or re.fullmatch(r"[0-9a-f]{64}", expected_hash) is None:
            failures.append(f"{name}: evidence SHA-256 is missing or invalid")
        if isinstance(evidence, str) and evidence.strip():
            evidence_path = (ROOT / evidence).resolve()
            try:
                evidence_path.relative_to(ROOT.resolve())
            except ValueError:
                failures.append(f"{name}: evidence path must be inside the repository")
            else:
                if not evidence_path.is_file():
                    failures.append(f"{name}: evidence file does not exist: {evidence}")
                elif evidence_path.stat().st_size == 0:
                    failures.append(f"{name}: evidence file is empty: {evidence}")
                elif isinstance(expected_hash, str) and re.fullmatch(r"[0-9a-f]{64}", expected_hash):
                    actual_hash = hashlib.sha256(evidence_path.read_bytes()).hexdigest()
                    if actual_hash != expected_hash:
                        failures.append(f"{name}: evidence SHA-256 mismatch: {evidence}")
    if failures:
        raise ValueError("installation acceptance incomplete: " + "; ".join(failures))
    return True


def main():
    try:
        validate_acceptance()
    except ValueError as error:
        print(f"installation acceptance blocked: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    print("installation acceptance: PASS")


if __name__ == "__main__":
    main()
