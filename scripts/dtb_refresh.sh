#!/bin/bash
# 仅重编 dtb（含 #address-cells 修复）并替换导出产物
set -e -o pipefail
cd /root/istoreos || exit 1
WIN=${ARS2_WIN:?set ARS2_WIN to the workspace path}
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)
TC=$(ls -d staging_dir/toolchain-aarch64* | head -1)
export PATH="/root/istoreos/$TC/bin:$PATH"
CROSS=$(ls "$TC/bin/" | grep -m1 'gcc$' | sed 's/gcc$//')

cp "$WIN/rtd1296-ars2.dts" target/linux/armsr/files/arch/arm64/boot/dts/realtek/rtd1296-ars2.dts
cp "$WIN/rtd1296-ars2.dts" "$KDIR/arch/arm64/boot/dts/realtek/rtd1296-ars2.dts"
make -C "$KDIR" ARCH=arm64 CROSS_COMPILE="$CROSS" realtek/rtd1296-ars2.dtb 2>&1 | grep -i 'warn\|error' | head -5
cp "$KDIR/arch/arm64/boot/dts/realtek/rtd1296-ars2.dtb" "$WIN/output/rtd1296-ars2.dtb"
rm -f "$WIN/output/ars2-25.12-Image"   # KDIR 的 Image 是 initramfs 版，避免误导
ls -la "$WIN/output/"
echo DTB_REFRESH_OK
