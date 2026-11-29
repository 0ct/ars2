#!/bin/sh
cd /tmp/rsq || exit 1
OFF=$(grep -abo "$(printf '\3757zXZ\000')" rootfs_orig.bin | head -1 | cut -d: -f1)
echo "首个 xz 流偏移: $OFF"
dd if=rootfs_orig.bin bs=1 skip="$OFF" count=300000 2>/dev/null > blk.xz
xz -lv blk.xz 2>&1 | grep -iE 'filter|check|stream|error' | head -6
echo "--- 解压测试 ---"
xz -dc blk.xz 2>/dev/null | wc -c
