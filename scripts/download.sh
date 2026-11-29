#!/bin/bash
set -e -o pipefail
cd /root/istoreos
rm -f dl/*.dl dl/*.hash dl/*.flock 2>/dev/null
export DOWNLOAD_MIRROR="https://mirrors.tuna.tsinghua.edu.cn/kernel/v6.x;https://sources.cdn.openwrt.org;https://sources.openwrt.org"
make -j16 download V=s 2>&1 | grep -Ev '^\+ ' | tail -40
echo "DOWNLOAD_EXIT=$?"
