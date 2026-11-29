#!/bin/sh
# GMAC 移植编译迭代：同步源码并对外部模块编译，输出错误
cd /root/istoreos || exit 1
KDIR=$(ls -d build_dir/target-aarch64*/linux-armsr_armv8/linux-6.12.* | head -1)
TC=$(ls -d staging_dir/toolchain-aarch64* | head -1)
export PATH="/root/istoreos/$TC/bin:$PATH"
CROSS=$(ls "$TC/bin/" | grep -m1 'gcc$' | sed 's/gcc$//')

rm -rf /root/rtkport/gmac
mkdir -p /root/rtkport
cp -r ${ARS2_WIN:?set ARS2_WIN to the workspace path}/port/gmac /root/rtkport/

cd /root/rtkport/gmac
make -C "/root/istoreos/$KDIR" M="$PWD" ARCH=arm64 CROSS_COMPILE="$CROSS" modules 2>&1 | grep -E 'error' | head -40
ls -la *.ko 2>/dev/null || echo "no ko yet"
