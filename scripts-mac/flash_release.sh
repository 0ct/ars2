#!/bin/sh
# flash_release.sh - rescue 中执行：内核(0x2200000)+DTB(0x670200)+fw table（由 gen_flash_combined.py 生成）
# 不写 bootcode/rescue/gold/p2/p3。
set -e
K=/tmp/k-release.bin; D=/tmp/d-release.bin; TAB=/tmp/t-release.bin
K_WANT=c932df1087da8a5f7eb0ec70e460343c3667b3d1f91ae5db6430e3c26937c4b3; KSIZE=21672448; KSEEK=69632; KCOUNT=42329
D_WANT=620c1e306d5d179458059e976c3aa30b341ccb162e87bb872eb5e5c30a325f22; DSIZE=10240; DSEEK=13185; DCOUNT=20
TAB_WANT=53651c10b4f6cb2910d3d169721c4b2c79f5600c4a956a263ab1285dcc533899; TSEEK=12544
P1=/tmp/p1-release.bin
P1_WANT=3b681a3b9e27cee4faab5364c0a44cf6156d401a87a028a6202896c4b382cbd3; P1SIZE=134209536
P1_OLD=3b681a3b9e27cee4faab5364c0a44cf6156d401a87a028a6202896c4b382cbd3
OLDS="53651c10b4f6cb2910d3d169721c4b2c79f5600c4a956a263ab1285dcc533899"
BAD=7ec448386c4da463df48404a3567dfacdb8879f8f18803868eafb0012aa9064c
chk() { G=$(sha256sum "$1"); G=${G%% *}; [ "$G" = "$2" ] || { echo "ABORT: hash $1: $G"; exit 1; }; S=$(wc -c < "$1" | tr -d "[:space:]"); [ "$S" = "$3" ] || { echo "ABORT: size $1: $S"; exit 1; }; }
for f in "$K" "$D" "$TAB" "$P1"; do [ -f "$f" ] || { echo "ABORT: missing $f"; exit 1; }; done
chk "$K" "$K_WANT" "$KSIZE"; chk "$D" "$D_WANT" "$DSIZE"; chk "$TAB" "$TAB_WANT" 512; chk "$P1" "$P1_WANT" "$P1SIZE"
echo "staged files ok"
CURT=$(dd if=/dev/mmcblk0 bs=512 skip=$TSEEK count=1 2>/dev/null | sha256sum); CURT=${CURT%% *}
echo "current table: $CURT"
OK=0; for o in $OLDS $TAB_WANT $BAD; do [ "$CURT" = "$o" ] && OK=1; done
[ "$OK" = 1 ] || { echo "ABORT: unknown table content"; exit 1; }
CURP1=$(dd if=/dev/mmcblk0p1 2>/dev/null | sha256sum); CURP1=${CURP1%% *}
echo "current p1: $CURP1"
[ "$CURT" = "$BAD" ] || [ "$CURP1" = "$P1_OLD" ] || [ "$CURP1" = "$P1_WANT" ] || { echo "ABORT: unknown p1 content"; exit 1; }
dd if="$K" of=/dev/mmcblk0 bs=512 seek=$KSEEK count=$KCOUNT conv=notrunc 2>&1
dd if="$D" of=/dev/mmcblk0 bs=512 seek=$DSEEK count=$DCOUNT conv=notrunc 2>&1
dd if="$TAB" of=/dev/mmcblk0 bs=512 seek=$TSEEK count=1 conv=notrunc 2>&1
dd if="$P1" of=/dev/mmcblk0p1 bs=1M conv=notrunc 2>&1
sync
rb() { R=$(dd if=/dev/mmcblk0 bs=512 skip="$1" count="$2" 2>/dev/null | sha256sum); R=${R%% *}; echo "$4 readback: $R"; [ "$R" = "$3" ] || { echo "WRITE_FAIL $4"; exit 1; }; }
rb $KSEEK $KCOUNT "$K_WANT" kernel; rb $DSEEK $DCOUNT "$D_WANT" dtb; rb $TSEEK 1 "$TAB_WANT" table
R=$(dd if=/dev/mmcblk0p1 2>/dev/null | sha256sum); R=${R%% *}; echo "p1 readback: $R"; [ "$R" = "$P1_WANT" ] || { echo "WRITE_FAIL p1"; exit 1; }
echo WRITE_OK
