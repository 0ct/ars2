#!/bin/sh
# flash_rollback-quad-final.sh - rescue 中执行：内核(0x2200000)+DTB(0x670200)+fw table（由 gen_flash_combined.py 生成）
# 不写 bootcode/rescue/gold/p2/p3。
set -e
K=/tmp/k-rollback-quad-final.bin; D=/tmp/d-rollback-quad-final.bin; TAB=/tmp/t-rollback-quad-final.bin
K_WANT=1851f95153bca86a55b78d29a32e13e0b3c89420a4045c15d6a3529223f51932; KSIZE=21672448; KSEEK=69632; KCOUNT=42329
D_WANT=620c1e306d5d179458059e976c3aa30b341ccb162e87bb872eb5e5c30a325f22; DSIZE=10240; DSEEK=13185; DCOUNT=20
TAB_WANT=408b95169a562b41bae850650287f5844580f5ad9b4b5dcfd0f9cd7c06d07481; TSEEK=12544
P1=/tmp/p1-rollback-quad-final.bin
P1_WANT=ba77362677884cdabe6c0e422b7ae25a071f36dc704e500f22e277f027a57dbd; P1SIZE=134209536
P1_OLD=cadf795e2e5b05e17daae05756b572a8ff32f0d27349c3f07b858097d3840bd7
OLDS="408b95169a562b41bae850650287f5844580f5ad9b4b5dcfd0f9cd7c06d07481"
BAD=c1f25a87e659f9b72c1df23c8c276107c3a72e805bd680cf784f504d4bd7372f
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
