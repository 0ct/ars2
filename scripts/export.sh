#!/bin/sh
# 导出关键产物到 Windows 工作区
set -e
OUT=${ARS2_WIN:?set ARS2_WIN to the workspace path}/output
mkdir -p "$OUT"
cd /root/istoreos
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)
cp "$KDIR/arch/arm64/boot/dts/realtek/rtd1296-ars2.dtb" "$OUT/"
cp bin/targets/armsr/armv8/istoreos-armsr-armv8-generic-initramfs-kernel.bin "$OUT/"
cp bin/targets/armsr/armv8/istoreos-armsr-armv8-generic-kernel.bin "$OUT/"
cp bin/targets/armsr/armv8/istoreos-armsr-armv8-generic.manifest "$OUT/" 2>/dev/null || true
ls -la "$OUT"
