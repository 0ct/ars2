#!/bin/sh
# flash_kernel_hdrfix.sh — 在 rescue 中执行：把修补头后的 25.12 kernel 写入主 kernel 区
# 安全设计：先校验文件哈希与大小，再校验目标区域当前内容（必须是未修补版 kernel），
#           全部通过才写入，写后回读比对。不触碰 bootcode/rescue/DTB/fw table/p2。
# 兼容性：只用 rescue busybox 确定有的命令（sha256sum/dd/wc/tr/sync），不用 stat/awk。
set -e

F=/tmp/ars2-25.12-kernel-hdrfix.bin
WANT=a9244a036cf0b6d06ead24c6b79c7e9248cbd993125179927802a858c2d7c264
OLD=c1498d282d4959b82974e5f25205e30106488e511527fa66e8cd1621ecce99c8
CORRUPT=d8ca399c039491bf1e979d97592d29e331dddc6cdb2761b17656a855871042c4
SEEK=15453
COUNT=42197

[ -f "$F" ] || { echo "ABORT: missing $F"; exit 1; }
GOT=$(sha256sum "$F"); GOT=${GOT%% *}
echo "file sha256: $GOT"
[ "$GOT" = "$WANT" ] || { echo "ABORT: file hash mismatch"; exit 1; }
SIZE=$(wc -c < "$F" | tr -d '[:space:]')
echo "file size: $SIZE"
[ "$SIZE" = "21604864" ] || { echo "ABORT: size mismatch"; exit 1; }

echo "current kernel region sha256:"
CUR=$(dd if=/dev/mmcblk0 bs=512 skip=$SEEK count=$COUNT 2>/dev/null | sha256sum); CUR=${CUR%% *}
echo "  got: $CUR"
case "$CUR" in
  "$OLD")     echo "  state: pristine 25.12 kernel, ok to overwrite";;
  "$CORRUPT") echo "  state: known A/V KeepCurPic corruption, ok to overwrite";;
  "$WANT")    echo "  state: already flashed with hdrfix kernel, nothing to do"; exit 0;;
  *)          echo "ABORT: unknown region content, investigate before writing"; exit 1;;
esac

echo "writing $COUNT sectors @ sector $SEEK ..."
dd if="$F" of=/dev/mmcblk0 bs=512 seek=$SEEK count=$COUNT conv=notrunc 2>&1
sync

echo "readback verify:"
RB=$(dd if=/dev/mmcblk0 bs=512 skip=$SEEK count=$COUNT 2>/dev/null | sha256sum); RB=${RB%% *}
echo "  got:    $RB"
echo "  expect: $WANT"
[ "$RB" = "$WANT" ] && echo "WRITE_OK" || { echo "WRITE_FAIL"; exit 1; }
