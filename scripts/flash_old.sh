#!/bin/sh
# 刷出厂时代固件 r16755（验证 r16974 兼容性假设）
set -e
cd /root/ars2pack || exit 1
IP=${ARS2_RESCUE_IP:?set ARS2_RESCUE_IP}
SSHO="-o StrictHostKeyChecking=no -o ConnectTimeout=6"

if [ ! -f old.img ]; then
  curl -sfL -o old.img 'https://fw.koolcenter.com/iStoreOS/ars2/openwrt-21.02.2-r16755-9d6019ba30-realtek-rtd129x-ars2-squashfs.install.img'
fi
ls -la old.img
rm -rf oldx && mkdir oldx && tar -xf old.img -C oldx
echo "== 旧版四件套 =="
md5sum oldx/emmc.Image oldx/rtd-129x.dtb oldx/fw_tbl.bin oldx/rootfs.bin
ls -la oldx/emmc.Image oldx/rootfs.bin

sshpass -p '' ssh $SSHO root@$IP 'cat > /tmp/ok.img' < oldx/emmc.Image
sshpass -p '' ssh $SSHO root@$IP 'cat > /tmp/or.bin' < oldx/rootfs.bin
sshpass -p '' ssh $SSHO root@$IP 'cat > /tmp/od.dtb' < oldx/rtd-129x.dtb
sshpass -p '' ssh $SSHO root@$IP 'cat > /tmp/of.bin' < oldx/fw_tbl.bin

sshpass -p '' ssh $SSHO root@$IP '
md5sum /tmp/ok.img /tmp/or.bin /tmp/od.dtb /tmp/of.bin
dd if=/tmp/ok.img of=/dev/mmcblk0 bs=512 seek=98304 conv=fsync 2>&1 | tail -1
dd if=/tmp/od.dtb of=/dev/mmcblk0 bs=512 seek=67584 conv=fsync 2>&1 | tail -1
dd if=/tmp/or.bin of=/dev/mmcblk0p1 bs=1M conv=fsync 2>&1 | tail -1
dd if=/tmp/of.bin of=/dev/mmcblk0 bs=512 seek=12544 conv=fsync 2>&1 | tail -1
sync
echo -n "kernel回读: "; dd if=/dev/mmcblk0 bs=1M skip=48 count=14 2>/dev/null | head -c $(wc -c < /tmp/ok.img) | md5sum
echo -n "fwtbl回读: "; dd if=/dev/mmcblk0 bs=512 skip=12544 count=1 2>/dev/null | head -c 496 | md5sum
sync
echo OLD_FLASHED
'
