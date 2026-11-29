#!/bin/sh
# 静态诊断 init：编译 + 重打 full rootfs squashfs（快速迭代通道）
set -e
cd /root || exit 1
export FORCE_UNSAFE_CONFIGURE=1
WIN=${ARS2_WIN:?set ARS2_WIN to the workspace path}
IP=${ARS2_RESCUE_IP:?set ARS2_RESCUE_IP}

apk add -q squashfs-tools 2>/dev/null || true

# 1. 静态编译 diag-init2
TC=$(ls -d /root/istoreos/staging_dir/toolchain-aarch64*/bin | head -1)
"$TC/aarch64-openwrt-linux-musl-gcc" -static -O2 -o /tmp/diag-init2 "$WIN/ref/diag_static.c"
file /tmp/diag-init2 2>/dev/null || true
ls -la /tmp/diag-init2

# 2. 解开 full rootfs → 加文件 → 重打
rm -rf /tmp/rsq && mkdir -p /tmp/rsq
cd /tmp/rsq
tar -xOf "$WIN/output/ars2-25.12-full.install.img" rootfs.bin > rootfs_orig.bin
unsquashfs -q -d rootfs rootfs_orig.bin
cp /tmp/diag-init2 rootfs/diag-init2
chmod 755 rootfs/diag-init2
# 原镜像块大小照抄（superblock offset 12, u32 LE）
BS=$(od -A n -t u4 -j 12 -N 4 rootfs_orig.bin | tr -d ' ')
echo "原块大小: $BS"
mksquashfs rootfs rootfs_new.bin -comp xz -b "${BS:-262144}" -noappend -quiet
ls -la rootfs_new.bin
md5sum rootfs_new.bin

# 3. 刷入 p1（不用 padded，直接写实际大小）
sshpass -p '' ssh -o StrictHostKeyChecking=no root@"$IP" 'cat > /tmp/rootfs_new.bin' < rootfs_new.bin
sshpass -p '' ssh -o StrictHostKeyChecking=no root@"$IP" 'dd if=/tmp/rootfs_new.bin of=/dev/mmcblk0p1 bs=1M conv=fsync 2>&1 | tail -1; sync; echo -n 回读:; dd if=/dev/mmcblk0p1 bs=1M count=8 2>/dev/null | head -c 8388608 | md5sum; echo -n 源前8MB:; head -c 8388608 /tmp/rootfs_new.bin | md5sum'
echo RSQ_DONE
