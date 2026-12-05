#!/usr/bin/env python3
import hashlib
import json
import os
import re
import sys
import tarfile
import tempfile
from pathlib import Path


def require(condition, message):
    if not condition:
        raise SystemExit(f"make_rescue_pack: {message}")


if len(sys.argv) != 5:
    raise SystemExit("usage: make_rescue_pack.py NAME SYSUPGRADE CURRENT_TABLE CURRENT_TABLE_SHA256")

name, image, table_path, old_table_sha = sys.argv[1:]
require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name), "NAME contains unsafe characters")
require(re.fullmatch(r"[0-9a-f]{64}", old_table_sha), "current table hash must be lowercase SHA-256 hex")
out = Path(os.environ.get("ARS2_WORK", Path(__file__).resolve().parent.parent)) / "output"
out.mkdir(parents=True, exist_ok=True)
old = Path(table_path).read_bytes()
sha = lambda b: hashlib.sha256(b).hexdigest()
require(len(old) == 512 and old[:8] == b"VERONA__", "invalid current fw table")
require(sha(old) == old_table_sha, "current fw table SHA-256 mismatch")
require(int.from_bytes(old[186:194], "little") == 0x2200000, "unexpected kernel offset")
require(int.from_bytes(old[314:322], "little") == 0x670200, "unexpected DTB offset")
require(sum(old[12:496]) & 0xffffffff == int.from_bytes(old[8:12], "little"), "current fw table checksum mismatch")

with tarfile.open(image, "r:") as tar:
    expected = {"sysupgrade-ars2", *("sysupgrade-ars2/" + n for n in ("CONTROL", "kernel", "dtb", "root", "manifest.json"))}
    members = tar.getmembers()
    names = [member.name for member in members]
    if len(names) != len(set(names)) or set(names) != expected:
        raise SystemExit("invalid or duplicate ARS2 sysupgrade tar members")
    for member in members:
        if member.name == "sysupgrade-ars2":
            if not member.isdir():
                raise SystemExit("invalid ARS2 sysupgrade root entry")
        elif not member.isfile():
            raise SystemExit("ARS2 sysupgrade payloads must be regular files")
    require(tar.extractfile("sysupgrade-ars2/CONTROL").read() == b"BOARD=ars2\n", "CONTROL board mismatch")
    manifest = json.load(tar.extractfile("sysupgrade-ars2/manifest.json"))
    payloads = {n: tar.extractfile("sysupgrade-ars2/" + n).read() for n in ("kernel", "dtb", "root")}

require(manifest["layout"] == 1, "unsupported layout")
require(manifest["kernel_offset"] == 0x2200000, "manifest kernel offset mismatch")
require(manifest["dtb_offset"] == 0x670200, "manifest DTB offset mismatch")
require(manifest["fwtable_offset"] == 0x620000, "manifest fw table offset mismatch")
for n, data in payloads.items():
    require(len(data) == manifest[n + "_size"], f"{n} size mismatch")
    require(sha(data) == manifest[n + "_sha256"], f"{n} SHA-256 mismatch")
kernel, dtb, root = payloads["kernel"], payloads["dtb"], payloads["root"]
require(len(kernel) == 21672448 and len(kernel) % 512 == 0, "invalid kernel size")
require(kernel[56:60] == b"ARM\x64", "invalid ARM64 kernel header")
require(int.from_bytes(kernel[8:16], "little") == 0x280000, "invalid kernel load offset")
require(int.from_bytes(kernel[60:64], "little") == 0, "kernel res5 is not zero")
require(0x2200000 + len(kernel) <= 0x6000000, "kernel exceeds its region")
require(dtb[:4] == bytes.fromhex("d00dfeed") and 0 < len(dtb) <= 16384, "invalid DTB")
require(root[:4] == b"hsqs" and len(root) == 134209536, "invalid p1 SquashFS")
padded_dtb = dtb.ljust((len(dtb) + 511) // 512 * 512, b"\0")
require(0x670200 + len(padded_dtb) <= 0x2200000, "DTB overlaps kernel")

new = bytearray(old)
new[194:198] = len(kernel).to_bytes(4, "little")
new[198:202] = len(kernel).to_bytes(4, "little")
new[202:234] = bytes.fromhex(manifest["kernel_sha256"])
new[322:326] = len(dtb).to_bytes(4, "little")
new[330:362] = bytes.fromhex(manifest["dtb_sha256"])
new[8:12] = b"\0" * 4
new[8:12] = (sum(new[12:496]) & 0xffffffff).to_bytes(4, "little")
allowed = set(range(8, 12)) | set(range(194, 234)) | set(range(322, 326)) | set(range(330, 362))
require(all(i in allowed for i, (a, b) in enumerate(zip(old, new)) if a != b), "fw table changed outside allowed fields")

files = {
    f"ars2-25.12-kernel-{name}-hdrfix.bin": kernel,
    f"ars2-dtb-{name}.pad.bin": padded_dtb,
    f"ars2-fwtable-{name}.bin": bytes(new),
    f"ars2-p1-{name}.pad.img": root,
}
with tempfile.TemporaryDirectory(prefix=f".{name}-", dir=out) as temporary:
    staging = Path(temporary)
    for filename, data in files.items():
        (staging / filename).write_bytes(data)
    for filename in files:
        (out / filename).unlink(missing_ok=True)
    for filename in files:
        (staging / filename).replace(out / filename)
for filename, data in files.items():
    print(filename, len(data), sha(data))
