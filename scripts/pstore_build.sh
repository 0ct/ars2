#!/bin/sh
# pstore/ramoops 版内核：config 追加 + 重编内核/dtb + 重打包
set -e
cd /root/istoreos || exit 1
export FORCE_UNSAFE_CONFIGURE=1
WIN=${ARS2_WIN:?set ARS2_WIN to the workspace path}
CFG=target/linux/armsr/armv8/config-6.12

# 1. 内核配置：ramoops + pstore_blk（块设备后端，日志写 p2）+ console 捕获
grep -q '^CONFIG_PSTORE_RAM=y' "$CFG" || echo 'CONFIG_PSTORE_RAM=y' >> "$CFG"
grep -q '^CONFIG_PSTORE_KMSG=y' "$CFG" || echo 'CONFIG_PSTORE_KMSG=y' >> "$CFG"
grep -q '^CONFIG_PSTORE_BLK=y' "$CFG" || echo 'CONFIG_PSTORE_BLK=y' >> "$CFG"
grep -q '^CONFIG_PSTORE_CONSOLE=y' "$CFG" || echo 'CONFIG_PSTORE_CONSOLE=y' >> "$CFG"

# 2. 同步 dts（含 ramoops 节点）
cp "$WIN/rtd1296-ars2.dts" target/linux/armsr/files/arch/arm64/boot/dts/realtek/rtd1296-ars2.dts

# 3. 重编内核 + dtb
make target/linux/clean 2>&1 | tail -1
make -j16 target/linux/compile 2>&1 | tail -4
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)
ls -la "$KDIR/arch/arm64/boot/Image" || exit 1
grep -c 'PSTORE_RAM=y' "$KDIR/.config"

# 4. 重打包
sh "$WIN/scripts/export.sh" >/dev/null 2>&1
sh "$WIN/scripts/make_install_img.sh" 2>&1 | grep -E '==='
echo "PSTORE_BUILD_DONE"
