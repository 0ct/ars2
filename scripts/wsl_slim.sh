#!/bin/sh
# WSL 侧精简：删除可再生中间产物，锁定上游版本信息
echo "=== 清理前 ==="
du -sh /root/* 2>/dev/null | sort -rh | head -10

# 1. dtc 验证用的一次性内核树（1.3GB+，随时可从 TUNA 重下）
rm -rf /root/linux-6.12 /root/linux-6.12.tar.xz
# 2. 驱动同步副本（脚本每次自动重建）
rm -rf /root/rtkport
# 3. 组包中间目录（make_install_img.sh 自动重建）
rm -rf /root/ars2pack/work_hybrid /root/ars2pack/work_full /root/ars2pack/verify /root/ars2pack/bl /root/ars2pack/rescue /root/ars2pack/img_gen_build
# 4. 残留的下载临时文件
rm -f /root/istoreos-25.12.tar.gz

echo "=== 上游版本锁定信息 ==="
cd /root/istoreos && echo "istoreos-25.12: $(git log -1 --format='%H %ci' 2>/dev/null)"
cd /root/istoreos-21.02 && echo "istoreos-21.02: $(git log -1 --format='%H %ci' 2>/dev/null)"
cd /root/BPI-W2-bsp && echo "BPI-W2-bsp rtk1296_ow: $(git log -1 --format='%H %ci' 2>/dev/null)"

echo "=== 清理后 ==="
du -sh /root/* 2>/dev/null | sort -rh | head -10
df -h / | tail -1
