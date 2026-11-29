#!/bin/bash
# 一键全链重建：三驱动集成（内核只构建一次）→ 完整固件 → 导出 → 打刷机包 → 校验
# 用法：wsl.exe -d kiri bash scripts/rebuild_all.sh
set -e -o pipefail
cd "$(dirname "$0")" 2>/dev/null || true
S=${ARS2_WIN:?set ARS2_WIN to the workspace path}/scripts

export SKIP_KERNEL_BUILD=1
sh "$S/emmc_integrate.sh"
sh "$S/gmac_integrate.sh"
sh "$S/sata_integrate.sh"
unset SKIP_KERNEL_BUILD

# 统一构建一次内核 + 完整固件
cd /root/istoreos
export FORCE_UNSAFE_CONFIGURE=1
make target/linux/clean 2>&1 | tail -1
make -j16 target/linux/compile 2>&1 | tail -3
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)
ls -la "$KDIR/arch/arm64/boot/Image" || { echo "KERNEL_BUILD_FAILED"; exit 1; }

sh "$S/world.sh"
sh "$S/export.sh"
sh "$S/make_install_img.sh"
bash "$S/verify_img.sh"
echo "REBUILD_ALL_DONE"
