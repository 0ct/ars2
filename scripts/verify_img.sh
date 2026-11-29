#!/bin/bash
# 校验生成的 install.img：结构一致性 + 原版文件未动 + 替换文件正确
set -e
cd /root/ars2pack || exit 1
WIN=${ARS2_WIN:?set ARS2_WIN to the workspace path}
V=hybrid

rm -rf verify && mkdir verify && tar -xf "$WIN/output/ars2-25.12-$V.install.img" -C verify

echo "=== 文件清单对比（应与官方一致）==="
diff <(ls official | sort) <(ls verify | sort) && echo "LIST_OK"

echo "=== 必须原版的文件 md5 对比（bootcode/rescue/audio/install_a）==="
for f in install_a bluecore.audio rescue.audio rescue.Image rescue.cpio.gz \
         rescue.dtb rescue.emmc.dtb rescue.root.emmc.cpio.gz_pad.img \
         omv/bootloader.tar etc.bin; do
  A=$(md5sum "official/$f" | cut -d' ' -f1)
  B=$(md5sum "verify/$f" | cut -d' ' -f1)
  [ "$A" = "$B" ] && echo "OK  $f" || echo "DIFF!! $f"
done

echo "=== 必须替换的文件 ==="
A=$(md5sum /root/istoreos/bin/targets/armsr/armv8/istoreos-armsr-armv8-generic-kernel.bin | cut -d' ' -f1)
B=$(md5sum verify/emmc.Image | cut -d' ' -f1)
[ "$A" = "$B" ] && echo "OK  emmc.Image = 25.12 kernel" || echo "DIFF!! emmc.Image"
A=$(md5sum "$WIN/output/rtd1296-ars2.dtb" | cut -d' ' -f1)
B=$(md5sum verify/rtd-129x.dtb | cut -d' ' -f1)
[ "$A" = "$B" ] && echo "OK  rtd-129x.dtb = ars2 dtb" || echo "DIFF!! dtb"

echo "=== 内核格式 ==="
file verify/emmc.Image

echo "=== fw_tbl 包含新内核大小？==="
ls -la verify/emmc.Image official/emmc.Image
cmp -s verify/fw_tbl.bin official/fw_tbl.bin && echo "fw_tbl 与官方相同(异常!)" || echo "fw_tbl 已更新(正确)"

echo "=== busybox tar 兼容性（设备端 platform_check_image 等价检查）==="
if tar -tf "$WIN/output/ars2-25.12-$V.install.img" | grep -q '^\./'; then
  echo "FAIL: tar 成员带 ./ 前缀（设备端 busybox tar 按精确名找不到 config.txt）"
  exit 1
else
  echo "OK  成员名为裸文件名"
fi
tar -xOf "$WIN/output/ars2-25.12-$V.install.img" config.txt | grep -q 'part = rootfs' \
  && echo "OK  config.txt 可按精确名提取且含 rootfs 行" \
  || { echo "FAIL: config.txt 精确名提取失败"; exit 1; }

echo "=== install_a 执行位（丢失会导致 stage2 Permission denied 静默失败）==="
tar -tvf "$WIN/output/ars2-25.12-$V.install.img" | grep 'install_a' | grep -q '^-rwx' \
  && echo "OK  install_a 带执行位" \
  || { echo "FAIL: install_a 无执行位"; exit 1; }

echo "=== config.txt 关键行 ==="
grep -E 'bootcode|update_etc|install_dtb|linuxKernel|kernelDT|part = rootfs' verify/config.txt
