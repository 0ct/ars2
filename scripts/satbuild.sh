#!/bin/sh
# SATA 移植编译迭代
cd /root/istoreos || exit 1
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)
TC=$(ls -d staging_dir/toolchain-aarch64* | head -1)
export PATH="/root/istoreos/$TC/bin:$PATH"
CROSS=$(ls "$TC/bin/" | grep -m1 'gcc$' | sed 's/gcc$//')

rm -rf /root/rtkport/sata
mkdir -p /root/rtkport
cp -r ${ARS2_WIN:?set ARS2_WIN to the workspace path}/port/sata /root/rtkport/
# 复用 gmac 的 stub 头
cp -r ${ARS2_WIN:?set ARS2_WIN to the workspace path}/port/gmac/include /root/rtkport/sata/ 2>/dev/null
cp ${ARS2_WIN:?set ARS2_WIN to the workspace path}/port/gmac/chip_stub.c /root/rtkport/sata/ 2>/dev/null

cd /root/rtkport/sata
make -C "/root/istoreos/$KDIR" M="$PWD" ARCH=arm64 CROSS_COMPILE="$CROSS" modules 2>&1 | grep -E 'error|undefined' | head -30
ls -la *.ko 2>/dev/null || echo "no ko yet"
