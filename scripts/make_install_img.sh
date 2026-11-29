#!/bin/sh
# 制作 ARS2 25.12 install.img：
#   以官方包为底（bootcode/rescue/audio/install_a 全部原版），
#   仅替换 emmc.Image / rtd-129x.dtb / rootfs.bin，
#   用 rtd129x_img_gen 重新生成 fw_tbl.bin / gold_fw_tbl.bin / mbr.bin / config.txt / layout.txt
set -e
cd /root/ars2pack || exit 1
WIN=${ARS2_WIN:?set ARS2_WIN to the workspace path}
ISTOREOS21=/root/istoreos-21.02

# 1. 编译 rtd129x_img_gen（host 工具）
if [ ! -x img_gen_build/rtd129x_img_gen ]; then
  rm -rf img_gen_build && mkdir -p img_gen_build && cd img_gen_build
  cmake "$ISTOREOS21/tools/rtd129x_img_gen/src" >/dev/null
  make 2>&1 | tail -2
  cd ..
fi
IMGGEN=$(find img_gen_build -name rtd129x_img_gen -type f | head -1)
echo "IMGGEN=$IMGGEN"
"$IMGGEN" 2>&1 | head -2 || true

# 2. 组包函数
make_variant() {
  NAME=$1; ROOTFS_SRC=$2
  echo "=== 制作变体 $NAME ==="
  rm -rf "work_$NAME" && cp -r official "work_$NAME"
  # 替换三件套
  cp /root/istoreos/bin/targets/armsr/armv8/istoreos-armsr-armv8-generic-kernel.bin "work_$NAME/emmc.Image"
  cp "$WIN/output/rtd1296-ars2.dtb" "work_$NAME/rtd-129x.dtb"
  if [ "$ROOTFS_SRC" = "25.12" ]; then
    zcat /root/istoreos/bin/targets/armsr/armv8/istoreos-armsr-armv8-generic-squashfs-rootfs.img.gz > "work_$NAME/rootfs.bin"
  fi
  # 重新生成表文件（在包目录内运行）
  "$IMGGEN" "$ISTOREOS21/target/linux/realtek/image/config/emmc_8gb.json" "$PWD/work_$NAME"
  # MBR reserves 16 sectors from the declared partition size; keep the payload within that limit.
  ROOTFS_PART_SIZE=$(awk '$1 == "part" && $3 == "rootfs" { print $7; exit }' "work_$NAME/config.txt")
  [ -n "$ROOTFS_PART_SIZE" ] || { echo "rootfs partition size missing"; exit 1; }
  ROOTFS_MAX_SIZE=$((ROOTFS_PART_SIZE - 16 * 512))
  ROOTFS_SIZE=$(stat -c %s "work_$NAME/rootfs.bin")
  if [ "$ROOTFS_SIZE" -gt "$ROOTFS_MAX_SIZE" ]; then
    truncate -s "$ROOTFS_MAX_SIZE" "work_$NAME/rootfs.bin"
    ROOTFS_SIZE=$ROOTFS_MAX_SIZE
  fi
  echo "rootfs payload size: $ROOTFS_SIZE (partition limit: $ROOTFS_MAX_SIZE)"
  # 与官方 config.txt 对比（人工核查点）
  echo "--- config.txt diff（< 官方 > 新） ---"
  diff official/config.txt "work_$NAME/config.txt" || true
  # 权限防御：install_a 必须带执行位（在 Windows 侧打包会丢，WSL 侧 chmod 保底）
  chmod 755 "work_$NAME/install_a"
  # 打包（成员名必须是裸文件名：设备端 busybox tar 按精确名找 config.txt，
  # 用 `tar -cf ... .` 会产生 ./ 前缀导致 platform_check_image 失败）
  OUT="$WIN/output/ars2-25.12-$NAME.install.img"
  rm -f "$OUT"
  ( cd "work_$NAME" && tar -cf "$OUT" $(ls) )
  ls -la "$OUT"
}

# 变体 A：25.12 内核+dtb + 官方 21.02 rootfs（完整 iStoreOS 界面，推荐首刷）
#   第二参数非 "25.12" 即保留官方 rootfs 不替换
make_variant hybrid official
# 变体 B：全套 25.12（纯净对照）
make_variant full 25.12

echo "=== 产物 ==="
ls -la "$WIN/output/"*.install.img
