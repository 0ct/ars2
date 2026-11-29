#!/usr/bin/env python3
import hashlib
import json
import os
import sys
import tarfile
from pathlib import Path

if len(sys.argv) != 5:
    raise SystemExit("usage: make_rescue_pack.py NAME SYSUPGRADE CURRENT_TABLE CURRENT_TABLE_SHA256")

name, image, table_path, old_table_sha = sys.argv[1:]
out = Path(os.environ.get("ARS2_WORK", Path(__file__).resolve().parent.parent)) / "output"
out.mkdir(parents=True, exist_ok=True)
old = Path(table_path).read_bytes()
sha = lambda b: hashlib.sha256(b).hexdigest()
assert len(old) == 512 and old[:8] == b"VERONA__"
assert sha(old) == old_table_sha
assert int.from_bytes(old[186:194], "little") == 0x2200000
assert int.from_bytes(old[314:322], "little") == 0x670200
assert sum(old[12:496]) & 0xffffffff == int.from_bytes(old[8:12], "little")

with tarfile.open(image, "r:") as tar:
    expected = {"sysupgrade-ars2", *("sysupgrade-ars2/" + n for n in ("CONTROL", "kernel", "dtb", "root", "manifest.json"))}
    assert set(tar.getnames()) == expected
    assert tar.extractfile("sysupgrade-ars2/CONTROL").read() == b"BOARD=ars2\n"
    manifest = json.load(tar.extractfile("sysupgrade-ars2/manifest.json"))
    payloads = {n: tar.extractfile("sysupgrade-ars2/" + n).read() for n in ("kernel", "dtb", "root")}

assert manifest["layout"] == 1
assert manifest["kernel_offset"] == 0x2200000
assert manifest["dtb_offset"] == 0x670200
assert manifest["fwtable_offset"] == 0x620000
for n, data in payloads.items():
    assert len(data) == manifest[n + "_size"]
    assert sha(data) == manifest[n + "_sha256"]
kernel, dtb, root = payloads["kernel"], payloads["dtb"], payloads["root"]
assert len(kernel) == 21672448 and len(kernel) % 512 == 0
assert kernel[56:60] == b"ARM\x64"
assert int.from_bytes(kernel[8:16], "little") == 0x280000
assert int.from_bytes(kernel[60:64], "little") == 0
assert 0x2200000 + len(kernel) <= 0x6000000
assert dtb[:4] == bytes.fromhex("d00dfeed") and len(dtb) <= 16384
assert root[:4] == b"hsqs" and len(root) == 134209536
padded_dtb = dtb.ljust((len(dtb) + 511) // 512 * 512, b"\0")
assert 0x670200 + len(padded_dtb) <= 0x2200000

new = bytearray(old)
new[194:198] = len(kernel).to_bytes(4, "little")
new[198:202] = len(kernel).to_bytes(4, "little")
new[202:234] = bytes.fromhex(manifest["kernel_sha256"])
new[322:326] = len(dtb).to_bytes(4, "little")
new[330:362] = bytes.fromhex(manifest["dtb_sha256"])
new[8:12] = b"\0" * 4
new[8:12] = (sum(new[12:496]) & 0xffffffff).to_bytes(4, "little")
allowed = set(range(8, 12)) | set(range(194, 234)) | set(range(322, 326)) | set(range(330, 362))
assert all(i in allowed for i, (a, b) in enumerate(zip(old, new)) if a != b)

files = {
    f"ars2-25.12-kernel-{name}-hdrfix.bin": kernel,
    f"ars2-dtb-{name}.pad.bin": padded_dtb,
    f"ars2-fwtable-{name}.bin": bytes(new),
    f"ars2-p1-{name}.pad.img": root,
}
for filename, data in files.items():
    (out / filename).write_bytes(data)
    print(filename, len(data), sha(data))
