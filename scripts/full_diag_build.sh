#!/bin/sh
# full-diag 变体：注入诊断脚本到 armsr base-files，增量重编 rootfs，重打 full 包
set -e
cd /root/istoreos || exit 1
export FORCE_UNSAFE_CONFIGURE=1
WIN=${ARS2_WIN:?set ARS2_WIN to the workspace path}

# 1. 诊断脚本进 rootfs（target base-files 机制）
mkdir -p target/linux/armsr/base-files/etc/init.d target/linux/armsr/base-files/etc/rc.d
mkdir -p target/linux/armsr/base-files/lib/preinit
cp "$WIN/ref/zz-diaglog" target/linux/armsr/base-files/etc/init.d/zz-diaglog
chmod 755 target/linux/armsr/base-files/etc/init.d/zz-diaglog
ln -sf ../init.d/zz-diaglog target/linux/armsr/base-files/etc/rc.d/S99zz-diaglog
cp "$WIN/ref/00_diag_mark" target/linux/armsr/base-files/lib/preinit/00_diag_mark
cp "$WIN/ref/90_diag_mark" target/linux/armsr/base-files/lib/preinit/90_diag_mark
cp "$WIN/ref/diag-init" target/linux/armsr/base-files/diag-init
chmod 755 target/linux/armsr/base-files/diag-init

# 2. 重编 dtb（dts 已恢复无 init=）+ 增量 world（rootfs 重组）
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)
cp "$WIN/rtd1296-ars2.dts" target/linux/armsr/files/arch/arm64/boot/dts/realtek/rtd1296-ars2.dts
cp "$WIN/rtd1296-ars2.dts" "$KDIR/arch/arm64/boot/dts/realtek/rtd1296-ars2.dts"
TC=$(ls -d staging_dir/toolchain-aarch64* | head -1)
export PATH="/root/istoreos/$TC/bin:$PATH"
CROSS=$(ls "$TC/bin/" | grep -m1 'gcc$' | sed 's/gcc$//')
make -C "$KDIR" ARCH=arm64 CROSS_COMPILE="$CROSS" realtek/rtd1296-ars2.dtb 2>&1 | tail -1
make -j16 2>&1 | tail -3

# 3. 导出 + 重打 full 包
sh "$WIN/scripts/export.sh" >/dev/null 2>&1
sh "$WIN/scripts/make_install_img.sh" 2>&1 | grep -E '===|install.img$'
echo "FULL_DIAG_BUILD_DONE"
