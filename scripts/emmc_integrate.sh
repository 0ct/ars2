#!/bin/bash
set -o pipefail
# 把移植版 eMMC 驱动内置集成进 OpenWrt 25.12 内核并重建
set -e
cd /root/istoreos || exit 1
export FORCE_UNSAFE_CONFIGURE=1
WIN=${ARS2_WIN:?set ARS2_WIN to the workspace path}
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)

# 1. 驱动文件进 files 叠加层
DST=target/linux/armsr/files/drivers/mmc/host/rtkemmc_port
rm -rf "$DST"; mkdir -p "$DST"
cp "$WIN/port/emmc/rtkemmc.c" "$WIN/port/emmc/rtkemmc.h" \
   "$WIN/port/emmc/reg_mmc.h" "$WIN/port/emmc/reg_iso.h" \
   "$WIN/port/emmc/reg_sys.h" "$WIN/port/emmc/mmc_debug.h" \
   "$WIN/port/emmc/lockapi_stub.c" "$DST/"
cp "$WIN/port/emmc/Kbuild.builtin" "$DST/Makefile"
cp -r "$WIN/port/emmc/include" "$DST/"

# 2. 覆盖 drivers/mmc/host/Makefile（用 KDIR 中 6.12.94 原版 + 追加一行）
cp "$KDIR/drivers/mmc/host/Makefile" target/linux/armsr/files/drivers/mmc/host/Makefile
grep -q rtkemmc_port target/linux/armsr/files/drivers/mmc/host/Makefile || \
  echo 'obj-$(CONFIG_ARCH_REALTEK)		+= rtkemmc_port/' >> target/linux/armsr/files/drivers/mmc/host/Makefile
tail -3 target/linux/armsr/files/drivers/mmc/host/Makefile

# 3. 更新 dts
cp "$WIN/rtd1296-ars2.dts" target/linux/armsr/files/arch/arm64/boot/dts/realtek/rtd1296-ars2.dts

# 4. 重建内核（SKIP_KERNEL_BUILD=1 时跳过，供 rebuild_all.sh 串联去重）
if [ -z "$SKIP_KERNEL_BUILD" ]; then
  make target/linux/clean 2>&1 | tail -1
  make -j16 target/linux/compile 2>&1 | tail -5
  ls -la "$KDIR/arch/arm64/boot/Image" && echo KERNEL_IMAGE_OK
  ls -la "$KDIR/arch/arm64/boot/dts/realtek/rtd1296-ars2.dtb" && echo DTB_OK
else
  echo "SKIP_KERNEL_BUILD=1: 跳过内核重建（由调用方统一构建）"
fi
grep -c rtkemmc "$KDIR/drivers/mmc/host/built-in.a" 2>/dev/null || \
  ls "$KDIR/drivers/mmc/host/rtkemmc_port/" 2>/dev/null
