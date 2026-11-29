#!/bin/sh
# mac_integrate.sh — 把移植驱动内置集成进内核树；无 KDIR 时使用仓库内上游 Makefile
# shellcheck disable=SC2016
set -ex
ISTREE=${ISTOREOS:?set ISTOREOS to the iStoreOS source directory}
WIN=$(CDPATH='' cd -- "$(dirname "$0")/.." && pwd)
export PATH="/opt/homebrew/opt/gnu-sed/libexec/gnubin:/opt/homebrew/opt/coreutils/libexec/gnubin:$PATH"
cd "$ISTREE"

# ===== HWNAT（内建 rtd1295_hwnat）=====
# 源码取自 repo/port/hwnat。目标目录里的内建 Makefile 与 ars2_hwnat_cfg.h 不在源码里，
# 厂商顶层 Makefile/Kconfig 与所有编译产物都不同步，--delete 也不会清掉被排除的文件。
sync_hwnat() {
  HW_SRC="$WIN/port/hwnat"
  HW_DST=target/linux/armsr/files/drivers/soc/realtek/hwnat
  [ -d "$HW_SRC" ] || { echo "hwnat source not found: $HW_SRC"; exit 1; }
  if [ ! -f "$HW_DST/Makefile" ] || [ ! -f "$HW_DST/ars2_hwnat_cfg.h" ]; then
    echo "hwnat built-in Makefile/ars2_hwnat_cfg.h missing in $HW_DST"
    exit 1
  fi
  rsync -rlt --delete \
    --exclude='/Makefile' --exclude='/Makefile.Release' --exclude='/Makefile.vendor' \
    --exclude='/Kconfig' --exclude='/ars2_hwnat_cfg.h' --exclude='/.gitignore' \
    --exclude='*.o' --exclude='*.ko' --exclude='*.cmd' --exclude='*.mod' \
    --exclude='*.mod.c' --exclude='Module.symvers' --exclude='modules.order' \
    --exclude='.tmp_versions' --exclude='.DS_Store' \
    "$HW_SRC/" "$HW_DST/"
}
# 只同步 hwnat 源码，不需要 KDIR：mac_integrate.sh hwnat
if [ "${1:-}" = hwnat ]; then sync_hwnat; echo "=== hwnat sync done ==="; exit 0; fi

KDIR=$(find build_dir -maxdepth 3 -type d -path '*linux-armsr_armv8/linux-6.12.*' 2>/dev/null | head -1)
sync_hwnat

# ===== eMMC =====
DST=target/linux/armsr/files/drivers/mmc/host/rtkemmc_port
rm -rf "$DST"; mkdir -p "$DST"
cp "$WIN/port/emmc/rtkemmc.c" "$WIN/port/emmc/rtkemmc.h" \
   "$WIN/port/emmc/reg_mmc.h" "$WIN/port/emmc/reg_iso.h" \
   "$WIN/port/emmc/reg_sys.h" "$WIN/port/emmc/mmc_debug.h" \
   "$WIN/port/emmc/lockapi_stub.c" "$DST/"
cp "$WIN/port/emmc/Kbuild.builtin" "$DST/Makefile"
cp -r "$WIN/port/emmc/include" "$DST/"
if [ -n "$KDIR" ]; then
  cp "$KDIR/drivers/mmc/host/Makefile" target/linux/armsr/files/drivers/mmc/host/Makefile
fi
[ -f target/linux/armsr/files/drivers/mmc/host/Makefile ] || { echo "mmc host Makefile missing"; exit 1; }
grep -q rtkemmc_port target/linux/armsr/files/drivers/mmc/host/Makefile || \
  echo 'obj-$(CONFIG_ARCH_REALTEK)		+= rtkemmc_port/' >> target/linux/armsr/files/drivers/mmc/host/Makefile

# ===== GMAC =====
DST=target/linux/armsr/files/drivers/net/ethernet/realtek/r8169soc_port
rm -rf "$DST"; mkdir -p "$DST"
cp "$WIN/port/gmac/r8169soc.c" "$WIN/port/gmac/chip_stub.c" "$DST/"
cp "$WIN/port/gmac/Kbuild.builtin" "$DST/Makefile"
cp -r "$WIN/port/gmac/include" "$DST/"
if [ -n "$KDIR" ]; then
  cp "$KDIR/drivers/net/ethernet/realtek/Makefile" \
     target/linux/armsr/files/drivers/net/ethernet/realtek/Makefile
fi
[ -f target/linux/armsr/files/drivers/net/ethernet/realtek/Makefile ] || { echo "realtek net Makefile missing"; exit 1; }
grep -q r8169soc_port target/linux/armsr/files/drivers/net/ethernet/realtek/Makefile || \
  echo 'obj-$(CONFIG_ARCH_REALTEK)	+= r8169soc_port/' >> target/linux/armsr/files/drivers/net/ethernet/realtek/Makefile
# MII 由 8139CP 拉起
CFG=target/linux/armsr/armv8/config-6.12
sed -i '/^CONFIG_MII=/d; /^CONFIG_R8169=y$/d' "$CFG"
if grep -q '^CONFIG_8139CP=' "$CFG"; then
  sed -i 's/^CONFIG_8139CP=.*/CONFIG_8139CP=y/' "$CFG"
else
  echo 'CONFIG_8139CP=y' >> "$CFG"
fi

# ===== SATA =====
DST=target/linux/armsr/files/drivers/ata/rtk_sata_port
rm -rf "$DST"; mkdir -p "$DST"
cp "$WIN/port/sata/ahci_rtk.c" "$WIN/port/sata/phy-rtk-sata.c" "$DST/"
cp -r "$WIN/port/gmac/include" "$DST/"
cp "$WIN/port/sata/Kbuild.builtin" "$DST/Makefile"
if [ -n "$KDIR" ]; then
  cp "$KDIR/drivers/ata/Makefile" target/linux/armsr/files/drivers/ata/Makefile
fi
[ -f target/linux/armsr/files/drivers/ata/Makefile ] || { echo "ATA Makefile missing"; exit 1; }
grep -q rtk_sata_port target/linux/armsr/files/drivers/ata/Makefile || \
  echo 'obj-$(CONFIG_ARCH_REALTEK)	+= rtk_sata_port/' >> target/linux/armsr/files/drivers/ata/Makefile

# 同步 dts（确保最新）
cp "$WIN/rtd1296-ars2.dts" target/linux/armsr/files/arch/arm64/boot/dts/realtek/rtd1296-ars2.dts

echo "=== mac_integrate done ==="
grep -E 'CONFIG_(MII|8139CP|ARCH_REALTEK|SERIAL_8250_DW)' "$CFG"