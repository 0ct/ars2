#!/bin/sh
# 下载官方最新 install.img 并分析结构
set -e
mkdir -p /root/ars2pack && cd /root/ars2pack
F=openwrt-21.02.3-r16974-17b7b13984-realtek-rtd129x-ars2-squashfs.install.img
if [ ! -f "$F" ]; then
  curl -fL --connect-timeout 15 -o "$F" "https://fw.koolcenter.com/iStoreOS/ars2/$F"
fi
ls -la "$F"
echo "=== tar 内容清单 ==="
tar -tvf "$F"
mkdir -p official && tar -xf "$F" -C official
echo "=== 内核格式检查 ==="
file official/emmc.Image 2>/dev/null || true
od -A x -t x1z official/emmc.Image | head -5
echo "=== dtb 检查 ==="
file official/rtd-129x.dtb 2>/dev/null || od -A x -t x1z official/rtd-129x.dtb | head -2
echo "=== rootfs 检查 ==="
file official/rootfs.bin 2>/dev/null || od -A x -t x1z official/rootfs.bin | head -2
echo "=== config.txt ==="
cat official/config.txt 2>/dev/null | head -40
