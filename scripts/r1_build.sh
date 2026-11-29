#!/bin/sh
# R1: full rootfs 换 21.02 的 busybox+libc → 重打 → 刷 p1
set -e
cd /tmp || exit 1
[ -d cmp25 ] || { echo "cmp25 不存在"; exit 1; }

rm -rf r1 && cp -a cmp25 r1
# 换核心二进制组（21.02 版）
cp cmp21/bin/busybox r1/bin/busybox
cp -a cmp21/lib/libc.so r1/lib/libc.so
ls -la r1/bin/busybox r1/lib/libc.so r1/lib/ld-musl-aarch64.so.1

rm -f r1.bin
mksquashfs r1 r1.bin -comp xz -b 262144 -noappend -quiet
ls -la r1.bin

sshpass -p '' ssh -o StrictHostKeyChecking=no root@"$IP" 'cat > /tmp/r1.bin' < r1.bin
sshpass -p '' ssh -o StrictHostKeyChecking=no root@"$IP" '
dd if=/tmp/r1.bin of=/dev/mmcblk0p1 bs=1M conv=fsync 2>&1 | tail -1
sync
cmp /tmp/r1.bin /dev/mmcblk0p1 2>/dev/null; echo "cmp_exit=$? (1=EOF差异属正常)"
sync; echo R1_FLASHED; reboot'
