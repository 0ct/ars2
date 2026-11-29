#!/bin/sh
# 回滚 pstore/ramoops：恢复 v4 环境（原始等效内核 + 无 ramoops dtb）
set -e
cd /root/istoreos || exit 1
export FORCE_UNSAFE_CONFIGURE=1
CFG=target/linux/armsr/armv8/config-6.12

sed -i '/^CONFIG_PSTORE_RAM=/d; /^CONFIG_PSTORE_KMSG=/d; /^CONFIG_PSTORE_BLK=/d; /^CONFIG_PSTORE_CONSOLE=/d; /^CONFIG_MTD_PSTORE=/d; /^CONFIG_PSTORE_BLK_/d' "$CFG"
grep -c PSTORE "$CFG" || echo "config 已清理"

make target/linux/clean 2>&1 | tail -1
make -j16 target/linux/compile 2>&1 | tail -3
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)
ls -la "$KDIR/arch/arm64/boot/Image"
md5sum "$KDIR/arch/arm64/boot/Image"
cp "$KDIR/arch/arm64/boot/Image" bin/targets/armsr/armv8/istoreos-armsr-armv8-generic-kernel.bin
sh ${ARS2_WIN:?set ARS2_WIN to the workspace path}/scripts/make_install_img.sh 2>&1 | grep -c 'install.img$'
echo ROLLBACK_DONE
