#!/usr/bin/env python3
import argparse
import hashlib
import io
import json
import os
import tarfile
from pathlib import Path

ROOT_SIZE = 134209536
KERNEL_SIZE = 21672448
KERNEL_OFFSET = 0x2200000
KERNEL_END = 0x6000000
DTB_OFFSET = 0x670200
FWTABLE_OFFSET = 0x620000


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--board", required=True)
    parser.add_argument("--kernel", required=True)
    parser.add_argument("--rootfs", required=True)
    parser.add_argument("--dtb", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if args.board != "ars2":
        raise SystemExit("this packager only supports ARS2")

    kernel = Path(args.kernel).read_bytes()
    root = Path(args.rootfs).read_bytes()
    dtb = Path(args.dtb).read_bytes()
    if len(kernel) != KERNEL_SIZE:
        raise SystemExit("invalid ARS2 kernel length")
    if KERNEL_OFFSET + len(kernel) > KERNEL_END:
        raise SystemExit("ARS2 kernel overlaps the gold/rescue region")
    if kernel[56:60] != b"ARM\x64" or int.from_bytes(kernel[8:16], "little") != 0x280000:
        raise SystemExit("kernel header was not patched for Realtek")
    if int.from_bytes(kernel[60:64], "little") != 0:
        raise SystemExit("kernel res5 is not zero")
    if not dtb or len(dtb) > 16384 or dtb[:4] != bytes.fromhex("d00dfeed"):
        raise SystemExit("invalid ARS2 DTB")
    if DTB_OFFSET + (len(dtb) + 511) // 512 * 512 > KERNEL_OFFSET:
        raise SystemExit("ARS2 DTB overlaps the kernel region")
    if len(root) != ROOT_SIZE or root[:4] != b"hsqs":
        raise SystemExit("root must be a p1-sized SquashFS image")

    manifest = {
        "layout": 1,
        "kernel_offset": KERNEL_OFFSET,
        "kernel_size": len(kernel),
        "kernel_sha256": digest(kernel),
        "dtb_offset": DTB_OFFSET,
        "dtb_size": len(dtb),
        "dtb_sha256": digest(dtb),
        "root_size": len(root),
        "root_sha256": digest(root),
        "fwtable_offset": FWTABLE_OFFSET,
    }
    files = {
        "CONTROL": b"BOARD=ars2\n",
        "kernel": kernel,
        "dtb": dtb,
        "root": root,
        "manifest.json": json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode() + b"\n",
    }
    mtime = int(os.environ.get("SOURCE_DATE_EPOCH", "0"))
    output = Path(args.output)
    with tarfile.open(output, "w", format=tarfile.USTAR_FORMAT) as tar:
        for name in ["", *sorted(files)]:
            name = "sysupgrade-ars2/" + name
            info = tarfile.TarInfo(name)
            info.mtime = mtime
            info.uid = info.gid = 0
            info.uname = info.gname = "root"
            if name == "sysupgrade-ars2/":
                info.type = tarfile.DIRTYPE
                info.mode = 0o755
                tar.addfile(info)
                continue
            data = files[name.removeprefix("sysupgrade-ars2/")]
            info.size = len(data)
            info.mode = 0o600
            tar.addfile(info, io.BytesIO(data))
    print(f"ARS2 sysupgrade: {output} ({output.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
