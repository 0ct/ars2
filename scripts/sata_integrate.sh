#!/bin/bash
set -o pipefail
# SATA 移植版内置集成进 OpenWrt 25.12 内核并重建
set -e
cd /root/istoreos || exit 1
export FORCE_UNSAFE_CONFIGURE=1
WIN=${ARS2_WIN:?set ARS2_WIN to the workspace path}
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)

# 1. 驱动进 files 叠加层（ahci_rtk + phy-rtk-sata + chip_stub 放一起）
DST=target/linux/armsr/files/drivers/ata/rtk_sata_port
rm -rf "$DST"; mkdir -p "$DST"
cp "$WIN/port/sata/ahci_rtk.c" "$WIN/port/sata/phy-rtk-sata.c" "$DST/"
cp -r "$WIN/port/gmac/include" "$DST/"
cp "$WIN/port/sata/Kbuild.builtin" "$DST/Makefile"

# 2. 覆盖 drivers/ata/Makefile
cp "$KDIR/drivers/ata/Makefile" target/linux/armsr/files/drivers/ata/Makefile
grep -q rtk_sata_port target/linux/armsr/files/drivers/ata/Makefile || \
  echo 'obj-$(CONFIG_ARCH_REALTEK)	+= rtk_sata_port/' >> target/linux/armsr/files/drivers/ata/Makefile
tail -2 target/linux/armsr/files/drivers/ata/Makefile

# 3. 更新 dts
cp "$WIN/rtd1296-ars2.dts" target/linux/armsr/files/arch/arm64/boot/dts/realtek/rtd1296-ars2.dts

# 4. 重建内核（SKIP_KERNEL_BUILD=1 时跳过，供 rebuild_all.sh 串联去重）
if [ -z "$SKIP_KERNEL_BUILD" ]; then
  make target/linux/clean 2>&1 | tail -1
  make -j16 target/linux/compile 2>&1 | tail -5
  ls -la "$KDIR/arch/arm64/boot/Image" && echo KERNEL_IMAGE_OK
  ls -la "$KDIR/arch/arm64/boot/dts/realtek/rtd1296-ars2.dtb" && echo DTB_OK
  ls "$KDIR/drivers/ata/rtk_sata_port/"*.o 2>/dev/null && echo SATA_OBJ_OK
else
  echo "SKIP_KERNEL_BUILD=1: 跳过内核重建（由调用方统一构建）"
fi
