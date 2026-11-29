#!/bin/sh
set -e
CFG=/root/istoreos/target/linux/armsr/armv8/config-6.12
for KV in 'CONFIG_PSTORE_BLK_KMSG_SIZE=64' 'CONFIG_PSTORE_BLK_PMSG_SIZE=0' 'CONFIG_PSTORE_BLK_CONSOLE_SIZE=64' 'CONFIG_PSTORE_BLK_FTRACE_SIZE=0'; do
  K="${KV%%=*}"
  grep -q "^$K=" "$CFG" || echo "$KV" >> "$CFG"
done
tail -10 "$CFG"
cd /root/istoreos
export FORCE_UNSAFE_CONFIGURE=1
make -j16 target/linux/compile 2>&1 | tail -3
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)
ls -la "$KDIR/arch/arm64/boot/Image"
cp "$KDIR/arch/arm64/boot/Image" bin/targets/armsr/armv8/istoreos-armsr-armv8-generic-kernel.bin
sh ${ARS2_WIN:?set ARS2_WIN to the workspace path}/scripts/make_install_img.sh 2>&1 | grep -c 'install.img$'
echo PSTORE_FINAL_DONE
