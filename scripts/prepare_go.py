#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import platform
import shutil
import tarfile
import urllib.request
from pathlib import Path


def host_arch(machine):
    arch = {"aarch64": "arm64", "arm64": "arm64", "x86_64": "amd64", "amd64": "amd64"}.get(machine.lower())
    if not arch:
        raise SystemExit(f"unsupported Linux host architecture: {machine}")
    return arch


def cache_key(toolchain, machine, system, script):
    payload = {
        "schema": 1,
        "toolchain": toolchain,
        "arch": host_arch(machine),
        "system": system,
        "script_sha256": hashlib.sha256(script).hexdigest(),
    }
    rendered = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-key", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    lock = json.loads((root / "upstream.lock").read_text())
    toolchain = lock["toolchains"]["go"]
    machine = platform.machine()
    arch = host_arch(machine)
    if args.cache_key:
        key = cache_key(toolchain, machine, platform.system(), Path(__file__).read_bytes())
        print(f"cache_key={key}")
        return

    work = Path(os.environ.get("ARS2_WORK", root))
    base = work / ".cache" / "go" / toolchain["version"] / arch
    go_root = base / "go"
    if (go_root / "bin" / "go").is_file():
        print(go_root)
        return

    base.mkdir(parents=True, exist_ok=True)
    filename = f"go{toolchain['version']}.linux-{arch}.tar.gz"
    url = toolchain["url"].format(version=toolchain["version"], arch=arch)
    archive = base / (filename + ".part")
    extracted = base / "extract.tmp"
    shutil.rmtree(extracted, ignore_errors=True)
    digest = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(url, timeout=60) as response, archive.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
                digest.update(chunk)
                size += len(chunk)
        if size != toolchain["size"][arch]:
            raise SystemExit("Go archive size mismatch")
        if digest.hexdigest() != toolchain["sha256"][arch]:
            raise SystemExit("Go archive SHA-256 mismatch")
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar.getmembers():
                path = Path(member.name)
                if path.is_absolute() or ".." in path.parts:
                    raise SystemExit("unsafe path in Go archive")
                if member.issym() or member.islnk():
                    link = Path(member.linkname)
                    if link.is_absolute() or ".." in link.parts:
                        raise SystemExit("unsafe link in Go archive")
            tar.extractall(extracted)
        if go_root.exists():
            shutil.rmtree(go_root)
        os.replace(extracted / "go", go_root)
        shutil.rmtree(extracted, ignore_errors=True)
        archive.unlink()
        print(go_root)
    except BaseException:
        archive.unlink(missing_ok=True)
        shutil.rmtree(extracted, ignore_errors=True)
        raise


if __name__ == "__main__":
    main()
