#!/bin/sh
# identify_region.sh — 本地计算候选哈希，鉴定 eMMC kernel 区读到的 d8ca399c 是什么
set -e
K=/root/istoreos/bin/targets/armsr/armv8/istoreos-armsr-armv8-generic-kernel.bin
O=/root/ars2pack/official/emmc.Image
cd /tmp

echo "== 我们的 25.12 kernel（对照，应为 c1498d28...）:"
sha256sum "$K"

echo "== 官方 kernel + 我们的 kernel 尾部（官方包覆盖写后的典型残留形态）:"
tail -c +14143497 "$K" > idtail.bin
cat "$O" idtail.bin | sha256sum

echo "== 官方 kernel + 零填充到 21604864:"
head -c 7461368 /dev/zero > idzero.bin
cat "$O" idzero.bin | sha256sum

echo "== 官方 kernel 本身（14143496B）:"
sha256sum "$O"

rm -f idtail.bin idzero.bin
echo "目标值: d8ca399c039491bf1e979d97592d29e331dddc6cdb2761b17656a855871042c4"
