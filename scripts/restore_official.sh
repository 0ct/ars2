#!/bin/sh
# 恢复官方 21.02.3：dd 官方四件套 + 校验 + 重启
set -e
cd /root/ars2pack/official || exit 1
IP=${ARS2_RESCUE_IP:?set ARS2_RESCUE_IP}
SSHO="-o StrictHostKeyChecking=no -o ConnectTimeout=6"

sshpass -p '' ssh $SSHO root@$IP 'cat > /tmp/o_k.img' < emmc.Image
sshpass -p '' ssh $SSHO root@$IP 'cat > /tmp/o_r.bin' < rootfs.bin
sshpass -p '' ssh $SSHO root@$IP 'cat > /tmp/o_d.dtb' < rtd-129x.dtb
sshpass -p '' ssh $SSHO root@$IP 'cat > /tmp/o_f.bin' < fw_tbl.bin

sshpass -p '' ssh $SSHO root@$IP '
echo "== 传输校验（期望 99d872c8 / 5ae3c27f / b99c19fb / eb71d0c0）=="
md5sum /tmp/o_k.img /tmp/o_r.bin /tmp/o_d.dtb /tmp/o_f.bin
echo "== 写入 =="
dd if=/tmp/o_k.img of=/dev/mmcblk0 bs=512 seek=98304 conv=fsync 2>&1 | tail -1
dd if=/tmp/o_d.dtb of=/dev/mmcblk0 bs=512 seek=67584 conv=fsync 2>&1 | tail -1
dd if=/tmp/o_r.bin of=/dev/mmcblk0p1 bs=1M conv=fsync 2>&1 | tail -1
dd if=/tmp/o_f.bin of=/dev/mmcblk0 bs=512 seek=12544 conv=fsync 2>&1 | tail -1
sync
echo "== 回读校验 =="
echo -n "kernel: "; dd if=/dev/mmcblk0 bs=1M skip=48 count=14 2>/dev/null | head -c 14143496 | md5sum
echo -n "rootfs: "; cmp /tmp/o_r.bin /dev/mmcblk0p1 2>/dev/null; echo "cmp_exit=$?"
echo -n "fwtbl:  "; dd if=/dev/mmcblk0 bs=512 skip=12544 count=1 2>/dev/null | head -c 496 | md5sum
sync
echo OFFICIAL_RESTORED
'
