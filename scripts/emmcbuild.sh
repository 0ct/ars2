#!/bin/sh
# 同步移植源码到 WSL 本地并对外部模块做编译测试
set -e
cd /root/istoreos || exit 1
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)
TC=$(ls -d staging_dir/toolchain-aarch64* | head -1)
export PATH="/root/istoreos/$TC/bin:$PATH"
CROSS=$(ls "$TC/bin/" | grep -m1 'gcc$' | sed 's/gcc$//')

rm -rf /root/rtkport/emmc
mkdir -p /root/rtkport
cp -r ${ARS2_WIN:?set ARS2_WIN to the workspace path}/port/emmc /root/rtkport/

cd /root/rtkport/emmc
make -C "/root/istoreos/$KDIR" M="$PWD" ARCH=arm64 CROSS_COMPILE="$CROSS" modules 2>&1 | grep -E 'error|Error' | head -40
ls -la *.ko 2>/dev/null || echo "no ko yet"
