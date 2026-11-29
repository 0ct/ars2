#!/bin/bash
set -e -o pipefail
cd /root/istoreos || exit 1
export FORCE_UNSAFE_CONFIGURE=1
export DOWNLOAD_MIRROR="https://mirrors.tuna.tsinghua.edu.cn/kernel/v6.x;https://sources.cdn.openwrt.org;https://sources.openwrt.org"
make -j16 2>&1 | tail -12
echo "=== artifacts ==="
ls -la bin/targets/armsr/armv8/ 2>/dev/null
echo "WORLD_DONE"
