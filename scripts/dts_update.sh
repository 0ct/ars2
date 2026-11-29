#!/bin/bash
# 同步 dts 到 OpenWrt 树并重建 dtb + 内核 + 导出
set -e -o pipefail
cd /root/istoreos || exit 1
export FORCE_UNSAFE_CONFIGURE=1
WIN=${ARS2_WIN:?set ARS2_WIN to the workspace path}
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)

cp "$WIN/rtd1296-ars2.dts" target/linux/armsr/files/arch/arm64/boot/dts/realtek/rtd1296-ars2.dts

# 快速验证：直接在 KDIR 编译 dtb（files 叠加层的副本也同步）
cp "$WIN/rtd1296-ars2.dts" "$KDIR/arch/arm64/boot/dts/realtek/rtd1296-ars2.dts"
TC=$(ls -d staging_dir/toolchain-aarch64* | head -1)
export PATH="/root/istoreos/$TC/bin:$PATH"
CROSS=$(ls "$TC/bin/" | grep -m1 'gcc$' | sed 's/gcc$//')
make -C "$KDIR" ARCH=arm64 CROSS_COMPILE="$CROSS" realtek/rtd1296-ars2.dtb 2>&1 | tail -3
ls -la "$KDIR/arch/arm64/boot/dts/realtek/rtd1296-ars2.dtb" && echo DTB_OK

# 正式走 OpenWrt 集成（files 叠加层变了会重打包内核）
make -j16 target/linux/compile 2>&1 | tail -3
ls -la "$KDIR/arch/arm64/boot/Image" && echo KERNEL_OK

# 完整镜像 + 导出
make -j16 2>&1 | tail -3
sh "$WIN/scripts/export.sh"
echo ALL_DONE
