#!/bin/bash
set -e -o pipefail
cd /root/istoreos || exit 1
# git 走代理 + gitcode 兜底
git config --global url."https://ghfast.top/https://github.com/".insteadOf "https://github.com/"
./scripts/feeds update -a 2>&1 | tail -15
echo "FEEDS_UPDATE_EXIT=$?"
