#!/usr/bin/env python3
# gen_flash_combined.py <name> <old_table_sha256[,old2,...]> [old_p1_sha256]
# 读 output/ 中对应 kernel/dtb/fwtable；提供第三参数时同时刷入 ars2-p1-<name>.pad.img。
# 只生成脚本，不碰设备。
import sys, hashlib, os, re, tempfile
from pathlib import Path


def require(condition, message):
    if not condition:
        raise SystemExit(f'gen_flash_combined: {message}')


if len(sys.argv) not in (3, 4):
    raise SystemExit('usage: gen_flash_combined.py NAME OLD_TABLE_SHA256[,OLD2,...] [OLD_P1_SHA256]')
if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', sys.argv[1]):
    raise SystemExit('NAME must start with an alphanumeric and contain only alphanumerics, dot, underscore, or dash')

name = sys.argv[1]
olds = sys.argv[2].split(',')
if any(not re.fullmatch(r'[0-9a-f]{64}', value) for value in olds):
    raise SystemExit('old table hashes must be lowercase SHA-256 hex strings')
old_p1 = sys.argv[3] if len(sys.argv) > 3 else None
if old_p1 is not None and not re.fullmatch(r'[0-9a-f]{64}', old_p1):
    raise SystemExit('old p1 hash must be a lowercase SHA-256 hex string')
S = str(Path(__file__).resolve().parent) + '/'
O = str(Path(os.environ.get('ARS2_WORK', Path(__file__).resolve().parent.parent.parent)) / 'output') + '/'
kf, df, tf = (O + 'ars2-25.12-kernel-%s-hdrfix.bin' % name,
              O + 'ars2-dtb-%s.pad.bin' % name,
              O + 'ars2-fwtable-%s.bin' % name)
k, d, t = (open(p, 'rb').read() for p in (kf, df, tf))

require(0 < len(k) and len(k) % 512 == 0, 'kernel must be non-empty and sector aligned')
require(len(k) <= 32 * 1024 * 1024, 'kernel too large for 0x2200000 slot')
require(k[56:60] == b'ARM\x64', 'invalid ARM64 kernel header')
require(int.from_bytes(k[8:16], 'little') == 0x280000, 'invalid kernel load offset')
require(int.from_bytes(k[60:64], 'little') == 0, 'kernel res5 is not zero')
require(0 < len(d) and len(d) % 512 == 0 and len(d) <= 262144, 'dtb must be non-empty, sector aligned, and within its size limit')
require(d[:4] == bytes.fromhex('d00dfeed'), 'invalid DTB magic')
require(len(t) == 512 and t[:8] == b'VERONA__', 'bad fw table')
require(sum(t[12:496]) & 0xffffffff == int.from_bytes(t[8:12], 'little'), 'fw table checksum (byte-sum) mismatch')
require(int.from_bytes(t[186:194], 'little') == 0x2200000, 'fw table kernel offset mismatch')
require(int.from_bytes(t[314:322], 'little') == 0x670200, 'fw table DTB offset mismatch')
require(int.from_bytes(t[194:198], 'little') == len(k), 'fw table kernel length mismatch')
require(int.from_bytes(t[198:202], 'little') == len(k), 'fw table kernel allocation mismatch')
require(t[202:234] == hashlib.sha256(k).digest(), 'fw table kernel hash mismatch')
dtb_size = int.from_bytes(t[322:326], 'little')
require(0 < dtb_size <= len(d), 'fw table DTB length mismatch')
require(len(d) == (dtb_size + 511) // 512 * 512, 'DTB padding length mismatch')
require(d[dtb_size:] == bytes(len(d) - dtb_size), 'DTB padding must be zero')
require(t[330:362] == hashlib.sha256(d[:dtb_size]).digest(), 'fw table DTB hash mismatch')

sh = lambda b: hashlib.sha256(b).hexdigest()
bad_t = bytearray(t)
bad_t[8:12] = ((int.from_bytes(t[8:12], 'little') + 1) & 0xffffffff).to_bytes(4, 'little')
KSEEK, DSEEK, TSEEK = 69632, 13185, 12544
KCOUNT, DCOUNT = len(k) // 512, len(d) // 512

lines = ['#!/bin/sh',
'# flash_%s.sh - rescue 中执行：主系统 payload + fw table（由 gen_flash_combined.py 生成）' % name,
'# 不写 bootcode/rescue/gold/p2/p3。',
'set -e',
'K=/tmp/k-%s.bin; D=/tmp/d-%s.bin; TAB=/tmp/t-%s.bin; BADTAB=/tmp/tbad-%s.bin' % (name, name, name, name),
'K_WANT=%s; KSIZE=%d; KSEEK=%d; KCOUNT=%d' % (sh(k), len(k), KSEEK, KCOUNT),
'D_WANT=%s; DSIZE=%d; DSEEK=%d; DCOUNT=%d' % (sh(d), len(d), DSEEK, DCOUNT),
'TAB_WANT=%s; TSEEK=%d' % (sh(t), TSEEK)]

if old_p1:
    p1 = open(O + 'ars2-p1-%s.pad.img' % name, 'rb').read()
    require(len(p1) == 134209536 and p1[:4] == b'hsqs', 'p1 must be a partition-sized SquashFS image')
    lines += [
        'P1=/tmp/p1-%s.bin' % name,
        'P1_WANT=%s; P1SIZE=%d' % (sh(p1), len(p1)),
        'P1_OLD=%s' % old_p1,
    ]

lines += [
    'OLDS="%s"' % ' '.join(olds),
    'BAD=%s' % sh(bad_t),
    'chk() { G=$(sha256sum "$1"); G=${G%% *}; [ "$G" = "$2" ] || { echo "ABORT: hash $1: $G"; exit 1; }; S=$(wc -c < "$1" | tr -d "[:space:]"); [ "$S" = "$3" ] || { echo "ABORT: size $1: $S"; exit 1; }; }',
]
lines += (['for f in "$K" "$D" "$TAB" "$P1"; do [ -f "$f" ] || { echo "ABORT: missing $f"; exit 1; }; done'] if old_p1 else
          ['for f in "$K" "$D" "$TAB"; do [ -f "$f" ] || { echo "ABORT: missing $f"; exit 1; }; done'])
lines += [
    'chk "$K" "$K_WANT" "$KSIZE"; chk "$D" "$D_WANT" "$DSIZE"; chk "$TAB" "$TAB_WANT" 512' + ('; chk "$P1" "$P1_WANT" "$P1SIZE"' if old_p1 else ''),
    'cp "$TAB" "$BADTAB"',
    "printf '\\000' | dd of=\"$BADTAB\" bs=1 seek=0 conv=notrunc 2>&1",
    'RBAD=$(sha256sum "$BADTAB"); RBAD=${RBAD%% *}',
    'echo "staged files ok"',
    'CURT=$(dd if=/dev/mmcblk0 bs=512 skip=$TSEEK count=1 2>/dev/null | sha256sum); CURT=${CURT%% *}',
    'echo "current table: $CURT"',
    'OK=0; for o in $OLDS $TAB_WANT $BAD $RBAD; do [ "$CURT" = "$o" ] && OK=1; done',
    '[ "$OK" = 1 ] || { echo "ABORT: unknown table content"; exit 1; }',
]
if old_p1:
    lines += [
        'CURP1=$(dd if=/dev/mmcblk0p1 2>/dev/null | sha256sum); CURP1=${CURP1%% *}',
        'echo "current p1: $CURP1"',
        '[ "$CURT" = "$BAD" ] || [ "$CURT" = "$RBAD" ] || [ "$CURP1" = "$P1_OLD" ] || [ "$CURP1" = "$P1_WANT" ] || { echo "ABORT: unknown p1 content"; exit 1; }',
    ]
lines += [
    'rb() { R=$(dd if=/dev/mmcblk0 bs=512 skip="$1" count="$2" 2>/dev/null | sha256sum); R=${R%% *}; echo "$4 readback: $R"; [ "$R" = "$3" ] || { echo "WRITE_FAIL $4"; exit 1; }; }',
    'dd if="$BADTAB" of=/dev/mmcblk0 bs=512 seek=$TSEEK count=1 conv=notrunc 2>&1',
    'sync',
    'rb $TSEEK 1 "$RBAD" table-invalidate',
    'dd if="$K" of=/dev/mmcblk0 bs=512 seek=$KSEEK count=$KCOUNT conv=notrunc 2>&1',
    'dd if="$D" of=/dev/mmcblk0 bs=512 seek=$DSEEK count=$DCOUNT conv=notrunc 2>&1',
]
if old_p1:
    lines += ['dd if="$P1" of=/dev/mmcblk0p1 bs=1M conv=notrunc 2>&1']
lines += [
    'sync',
    'rb $KSEEK $KCOUNT "$K_WANT" kernel; rb $DSEEK $DCOUNT "$D_WANT" dtb',
]
if old_p1:
    lines += ['R=$(dd if=/dev/mmcblk0p1 2>/dev/null | sha256sum); R=${R%% *}; echo "p1 readback: $R"; [ "$R" = "$P1_WANT" ] || { echo "WRITE_FAIL p1"; exit 1; }']
lines += [
    'dd if="$TAB" of=/dev/mmcblk0 bs=512 seek=$TSEEK count=1 conv=notrunc 2>&1',
    'sync',
    'rb $TSEEK 1 "$TAB_WANT" table',
    'echo WRITE_OK', ''
]

out = S + 'flash_%s.sh' % name
script_path = Path(out)
temporary = None
try:
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='\n', dir=script_path.parent, prefix=script_path.name + '.', delete=False) as handle:
        temporary = Path(handle.name)
        handle.write('\n'.join(lines))
    temporary.chmod(0o644)
    temporary.replace(script_path)
finally:
    if temporary is not None:
        temporary.unlink(missing_ok=True)
print('wrote', out)
print('kernel', sh(k)[:16], len(k), 'B', KCOUNT, 'sectors')
print('dtb   ', sh(d)[:16], len(d), 'B', DCOUNT, 'sectors')
print('table ', sh(t)[:16])
if old_p1:
    print('p1    ', sh(p1)[:16], len(p1), 'B')
