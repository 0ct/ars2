#!/bin/sh
set -e
K=$(ls -d /root/istoreos/build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.94 | head -1)
cp "$K/arch/arm64/boot/Image" /root/istoreos/bin/targets/armsr/armv8/istoreos-armsr-armv8-generic-kernel.bin
md5sum /root/istoreos/bin/targets/armsr/armv8/istoreos-armsr-armv8-generic-kernel.bin
sh ${ARS2_WIN:?set ARS2_WIN to the workspace path}/scripts/make_install_img.sh 2>&1 | grep -E '==='
echo SYNC_PACK_DONE
