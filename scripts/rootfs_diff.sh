#!/bin/sh
# 零刷机静态对比：hybrid(21.02) vs full(25.12) rootfs 结构差异
set -e
cd /tmp || exit 1
rm -rf cmp21 cmp25 && mkdir -p cmp21 cmp25

# 解开两版 rootfs
tar -xOf ${ARS2_WIN:?set ARS2_WIN to the workspace path}/output/ars2-25.12-hybrid.install.img rootfs.bin > r21.bin
tar -xOf ${ARS2_WIN:?set ARS2_WIN to the workspace path}/output/ars2-25.12-full.install.img rootfs.bin > r25.bin
unsquashfs -q -d cmp21 r21.bin
unsquashfs -q -d cmp25 r25.bin

echo "===== /dev 节点对比 ====="
ls -la cmp21/dev/ | head -10
echo "---"
ls -la cmp25/dev/ | head -10

echo "===== /bin/sh 与 busybox ====="
ls -la cmp21/bin/sh cmp21/bin/busybox
ls -la cmp25/bin/sh cmp25/bin/busybox

echo "===== 动态链接器 ====="
ls -la cmp21/lib/ld-musl-aarch64.so.1 cmp25/lib/ld-musl-aarch64.so.1

echo "===== /init /sbin/init ====="
ls -la cmp21/init cmp25/init 2>/dev/null
ls -la cmp21/sbin/init cmp25/sbin/init 2>/dev/null

echo "===== busybox ELF 头对比（TYPE/entry/flags）====="
TC=$(ls -d /root/istoreos/staging_dir/toolchain-aarch64*/bin | head -1)
RE=$TC/aarch64-openwrt-linux-musl-readelf
echo "--- 21.02:"; "$RE" -h cmp21/bin/busybox | grep -E 'Type|Entry|Flags'
echo "--- 25.12:"; "$RE" -h cmp25/bin/busybox | grep -E 'Type|Entry|Flags'
echo "--- 21.02 INTERP:"; "$RE" -l cmp21/bin/busybox | grep -A1 INTERP | tail -1
echo "--- 25.12 INTERP:"; "$RE" -l cmp25/bin/busybox | grep -A1 INTERP | tail -1

echo "===== libc 版本 ====="
ls cmp21/lib/libc.so* cmp25/lib/libc.so* 2>/dev/null
strings cmp21/lib/libc.so | grep -m1 'musl' || true
strings cmp25/lib/libc.so | grep -m1 'musl' || true

echo "===== 文件数量与顶层结构 ====="
find cmp21 -type f | wc -l; find cmp25 -type f | wc -l
