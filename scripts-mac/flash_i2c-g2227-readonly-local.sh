#!/bin/sh
# flash_i2c-g2227-readonly-local.sh - rescue 中执行：主系统 payload + fw table（由 gen_flash_combined.py 生成）
# 不写 bootcode/rescue/gold/p2/p3。
set -e
K=/tmp/k-i2c-g2227-readonly-local.bin; D=/tmp/d-i2c-g2227-readonly-local.bin; TAB=/tmp/t-i2c-g2227-readonly-local.bin; BADTAB=/tmp/tbad-i2c-g2227-readonly-local.bin
K_WANT=d9d5b49ca55224a68eccf619d71d676d18ab9a2f05a80c9534fd0a8f58bfb112; KSIZE=21672448; KSEEK=69632; KCOUNT=42329
D_WANT=b4382068cb57e45d27b90884a580a5e43b49fd325f9c2641dfd6a3df65c4ad4a; DSIZE=11264; DSEEK=13185; DCOUNT=22
TAB_WANT=ae13714cad7fe356fea54893f9dd51fd1393c097673336ae27b6d5627080ec25; TSEEK=12544
P1=/tmp/p1-i2c-g2227-readonly-local.bin
P1_WANT=90cf96edaf2b65ad77069847f43fa8891e722ce32262591f7ef82c4030c12758; P1SIZE=134209536
P1_OLD=256a6f5a012713beab75b8d438836d7410311ae39e7f21444beb4f9d9e549421
OLDS="12c5f6b305810c3e8ad92644d2a25ddc60a4ada08764ea9c5e223d0fdea12df0 e1a527c25b656b4ab1eecaba8ba341897fcd0b10c285ca4536c81b7e801daae3"
BAD=a668d73e71485edd8ae8018fb384b2406d647ff505714b9772b0933e7d6d5852
chk() { G=$(sha256sum "$1"); G=${G%% *}; [ "$G" = "$2" ] || { echo "ABORT: hash $1: $G"; exit 1; }; S=$(wc -c < "$1" | tr -d "[:space:]"); [ "$S" = "$3" ] || { echo "ABORT: size $1: $S"; exit 1; }; }
for f in "$K" "$D" "$TAB" "$P1"; do [ -f "$f" ] || { echo "ABORT: missing $f"; exit 1; }; done
chk "$K" "$K_WANT" "$KSIZE"; chk "$D" "$D_WANT" "$DSIZE"; chk "$TAB" "$TAB_WANT" 512; chk "$P1" "$P1_WANT" "$P1SIZE"
cp "$TAB" "$BADTAB"
printf '\000' | dd of="$BADTAB" bs=1 seek=0 conv=notrunc 2>&1
RBAD=$(sha256sum "$BADTAB"); RBAD=${RBAD%% *}
echo "staged files ok"
CURT=$(dd if=/dev/mmcblk0 bs=512 skip=$TSEEK count=1 2>/dev/null | sha256sum); CURT=${CURT%% *}
echo "current table: $CURT"
OK=0; for o in $OLDS $TAB_WANT $BAD $RBAD; do [ "$CURT" = "$o" ] && OK=1; done
[ "$OK" = 1 ] || { echo "ABORT: unknown table content"; exit 1; }
CURP1=$(dd if=/dev/mmcblk0p1 2>/dev/null | sha256sum); CURP1=${CURP1%% *}
echo "current p1: $CURP1"
[ "$CURT" = "$BAD" ] || [ "$CURT" = "$RBAD" ] || [ "$CURP1" = "$P1_OLD" ] || [ "$CURP1" = "$P1_WANT" ] || { echo "ABORT: unknown p1 content"; exit 1; }
rb() { R=$(dd if=/dev/mmcblk0 bs=512 skip="$1" count="$2" 2>/dev/null | sha256sum); R=${R%% *}; echo "$4 readback: $R"; [ "$R" = "$3" ] || { echo "WRITE_FAIL $4"; exit 1; }; }
dd if="$BADTAB" of=/dev/mmcblk0 bs=512 seek=$TSEEK count=1 conv=notrunc 2>&1
sync
rb $TSEEK 1 "$RBAD" table-invalidate
dd if="$K" of=/dev/mmcblk0 bs=512 seek=$KSEEK count=$KCOUNT conv=notrunc 2>&1
dd if="$D" of=/dev/mmcblk0 bs=512 seek=$DSEEK count=$DCOUNT conv=notrunc 2>&1
dd if="$P1" of=/dev/mmcblk0p1 bs=1M conv=notrunc 2>&1
sync
rb $KSEEK $KCOUNT "$K_WANT" kernel; rb $DSEEK $DCOUNT "$D_WANT" dtb
R=$(dd if=/dev/mmcblk0p1 2>/dev/null | sha256sum); R=${R%% *}; echo "p1 readback: $R"; [ "$R" = "$P1_WANT" ] || { echo "WRITE_FAIL p1"; exit 1; }
dd if="$TAB" of=/dev/mmcblk0 bs=512 seek=$TSEEK count=1 conv=notrunc 2>&1
sync
rb $TSEEK 1 "$TAB_WANT" table
echo WRITE_OK
