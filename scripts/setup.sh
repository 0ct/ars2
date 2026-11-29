#!/bin/sh
# 在解压好的 /root/istoreos (istoreos-25.12) 中注入 ARS2 支持并配置 armsr/armv8
set -ex
cd /root/istoreos

WIN=${ARS2_WIN:?set ARS2_WIN to the workspace path}

# 1. 设备树：通过 files 叠加层进入内核树
mkdir -p target/linux/armsr/files/arch/arm64/boot/dts/realtek
cp "$WIN/rtd1296-ars2.dts" target/linux/armsr/files/arch/arm64/boot/dts/realtek/rtd1296-ars2.dts

# 1.1 ARS2 首次启动管理网络默认值
mkdir -p target/linux/armsr/base-files/etc/board.d
cp "$WIN/ref/ars2-board-network" target/linux/armsr/base-files/etc/board.d/20_ars2_network
chmod 755 target/linux/armsr/base-files/etc/board.d/20_ars2_network
mkdir -p target/linux/armsr/base-files/etc/dropbear
KEYS="$WIN/ref/ars2-authorized_keys.local"
[ -f "$KEYS" ] || { echo "Create $KEYS with your SSH public keys first"; exit 1; }
cp "$KEYS" target/linux/armsr/base-files/etc/dropbear/authorized_keys
chmod 600 target/linux/armsr/base-files/etc/dropbear/authorized_keys
mkdir -p target/linux/armsr/base-files/etc/uci-defaults
cp "$WIN/ref/ars2-fstab-defaults" target/linux/armsr/base-files/etc/uci-defaults/11-ars2-fstab
cp "$WIN/ref/ars2-dhcp-client" target/linux/armsr/base-files/etc/uci-defaults/11-ars2-dhcp-client

# 2. 注册 dtb：直接覆盖 realtek dts Makefile（内容与 6.12 一致 + ars2 行）
cp "$WIN/ref/realtek-dts-Makefile" target/linux/armsr/files/arch/arm64/boot/dts/realtek/Makefile
cp "$WIN/ref/armsr-image-Makefile" target/linux/armsr/image/Makefile

# 3. 内核配置：启用 Realtek 平台
grep -q '^CONFIG_ARCH_REALTEK=y' target/linux/armsr/armv8/config-6.12 || \
  echo 'CONFIG_ARCH_REALTEK=y' >> target/linux/armsr/armv8/config-6.12

# 4. git 走代理（feeds/下载用）
git config --global url."https://ghfast.top/https://github.com/".insteadOf "https://github.com/" || true

# 4.1 Alpine/gcc15 环境修复：tools/bc 自带 getopt.c 与 C23 冲突
grep -q 'std=gnu11' tools/bc/Makefile || \
  sed -i 's|^include $(INCLUDE_DIR)/host-build.mk|HOST_CFLAGS += -std=gnu11\n\ninclude $(INCLUDE_DIR)/host-build.mk|' tools/bc/Makefile

# 4.2 root 构建需要（tar 等包的 configure 检查）
grep -q 'FORCE_UNSAFE_CONFIGURE' ~/.profile 2>/dev/null || \
  echo 'export FORCE_UNSAFE_CONFIGURE=1' >> ~/.profile

# 5. 最小配置：armsr armv8
cat > .config <<'EOF'
CONFIG_TARGET_armsr=y
CONFIG_TARGET_armsr_armv8=y
CONFIG_TARGET_armsr_armv8_DEVICE_ars2=y
CONFIG_TARGET_ROOTFS_PARTSIZE=128
CONFIG_PACKAGE_luci=y
CONFIG_PACKAGE_luci-app-store=y
CONFIG_PACKAGE_luci-app-quickstart=y
CONFIG_PACKAGE_xz-utils=y
EOF
make defconfig

echo "=== setup done ==="
grep ARCH_REALTEK target/linux/armsr/armv8/config-6.12
