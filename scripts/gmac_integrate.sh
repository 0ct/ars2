#!/bin/bash
set -o pipefail
# GMAC 移植版内置集成进 OpenWrt 25.12 内核并重建
set -e
cd /root/istoreos || exit 1
export FORCE_UNSAFE_CONFIGURE=1
WIN=${ARS2_WIN:?set ARS2_WIN to the workspace path}
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)

# 1. 驱动进 files 叠加层
DST=target/linux/armsr/files/drivers/net/ethernet/realtek/r8169soc_port
rm -rf "$DST"; mkdir -p "$DST"
cp "$WIN/port/gmac/r8169soc.c" "$WIN/port/gmac/chip_stub.c" "$DST/"
cp "$WIN/port/gmac/Kbuild.builtin" "$DST/Makefile"
cp -r "$WIN/port/gmac/include" "$DST/"

# 2. 覆盖 realtek 网卡 Makefile
cp "$KDIR/drivers/net/ethernet/realtek/Makefile" \
   target/linux/armsr/files/drivers/net/ethernet/realtek/Makefile
grep -q r8169soc_port target/linux/armsr/files/drivers/net/ethernet/realtek/Makefile || \
  echo 'obj-$(CONFIG_ARCH_REALTEK)	+= r8169soc_port/' >> target/linux/armsr/files/drivers/net/ethernet/realtek/Makefile
tail -2 target/linux/armsr/files/drivers/net/ethernet/realtek/Makefile

# 3. 更新 dts
cp "$WIN/rtd1296-ars2.dts" target/linux/armsr/files/arch/arm64/boot/dts/realtek/rtd1296-ars2.dts

# 3.1 r8169soc 内置依赖 MII 框架。MII 是无提示 tristate，片段里的
# CONFIG_MII=y 会被忽略，其值由 select 它的符号决定；R8169 早已不再
# select MII，改用 8139CP（select MII，依赖 PCI，armsr 满足）拉到 y
CFG=target/linux/armsr/armv8/config-6.12
sed -i '/^CONFIG_MII=/d; /^CONFIG_R8169=y$/d' "$CFG"
if grep -q '^CONFIG_8139CP=' "$CFG"; then
  sed -i 's/^CONFIG_8139CP=.*/CONFIG_8139CP=y/' "$CFG"
else
  echo 'CONFIG_8139CP=y' >> "$CFG"
fi
grep -E '^CONFIG_(MII|8139CP)' "$CFG"

# 4. 重建内核（SKIP_KERNEL_BUILD=1 时跳过，供 rebuild_all.sh 串联去重）
if [ -z "$SKIP_KERNEL_BUILD" ]; then
  make target/linux/clean 2>&1 | tail -1
  make -j16 target/linux/compile 2>&1 | tail -5
  ls -la "$KDIR/arch/arm64/boot/Image" && echo KERNEL_IMAGE_OK
  ls -la "$KDIR/arch/arm64/boot/dts/realtek/rtd1296-ars2.dtb" && echo DTB_OK
  ls "$KDIR/drivers/net/ethernet/realtek/r8169soc_port/"*.o 2>/dev/null && echo GMAC_OBJ_OK
else
  echo "SKIP_KERNEL_BUILD=1: 跳过内核重建（由调用方统一构建）"
fi
