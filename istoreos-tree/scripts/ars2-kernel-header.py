#!/usr/bin/env python3
import struct
import sys
from pathlib import Path

if len(sys.argv) != 3:
    raise SystemExit(f"usage: {sys.argv[0]} input-image output-image")

src, dst = map(Path, sys.argv[1:])
data = bytearray(src.read_bytes())
if len(data) < 64 or data[56:60] != b"ARM\x64":
    raise SystemExit("not an ARM64 Image")

code1 = struct.unpack_from("<I", data, 4)[0]
if code1 & 0xFC000000 != 0x14000000:
    raise SystemExit("code1 is not an AArch64 B instruction")
imm = code1 & 0x03FFFFFF
if imm & 0x02000000:
    imm -= 0x04000000
target = 4 + imm * 4
if target <= 0 or target % 4:
    raise SystemExit("invalid code1 target")
struct.pack_into("<I", data, 0, 0x14000000 | (target // 4))
struct.pack_into("<Q", data, 8, 0x280000)
struct.pack_into("<I", data, 60, 0)
dst.write_bytes(data)
