#!/bin/sh
set -ex
ISTOREOS=${ISTOREOS:?set ISTOREOS to the iStoreOS source directory}
ROOT=$(CDPATH='' cd -- "$(dirname "$0")/.." && pwd)
SED=${SED:-sed}
export FORCE_UNSAFE_CONFIGURE=1
cd "$ISTOREOS"

rm -rf target/linux/generic target/linux/armsr
git archive d3e9c963ef8943602c8bade202af62185d0e16d5 target/linux/generic target/linux/armsr | tar -x
cp -Rp "$ROOT/istoreos-tree/." .
python3 "$ROOT/scripts/patch_kernel_olddefconfig.py" include/kernel-defaults.mk
python3 "$ROOT/scripts-mac/patch_dropbear_cve_2026_146431.py" package/network/services/dropbear
python3 "$ROOT/scripts/check_dropbear_security.py" package/network/services/dropbear
python3 "$ROOT/scripts-mac/patch_apk_conflicts.py" include/package-pack.mk
rm -f target/linux/armsr/base-files/etc/uci-defaults/12-ars2-quickstart-off
rm -f target/linux/armsr/base-files/etc/uci-defaults/11-ars2-dhcp-client
rm -f target/linux/armsr/base-files/usr/lib/lua/luci/controller/admin/ars2_upgrade.lua
rm -f target/linux/armsr/base-files/etc/init.d/ars2-net-performance
rm -f package/feeds/third/luci-app-baidupcs-web package/feeds/packages/prosody package/feeds/luci/luci-app-weechat
rm -f bin/rescan_nic
python3 "$ROOT/scripts-mac/patch_quickstart_home.py" feeds/nas_luci/luci/luci-app-quickstart
python3 "$ROOT/scripts-mac/patch_ars2_sysupgrade_ui.py" feeds/luci/modules/luci-mod-system/htdocs/luci-static/resources/view/system/flash.js feeds/luci/modules/luci-mod-system/root/usr/share/luci/menu.d/luci-mod-system.json
python3 "$ROOT/scripts-mac/patch_ars2_docker.py" feeds/packages/utils/dockerd/files/dockerd.init feeds/packages/utils/dockerd/files/lib/fstab.d/dockerd.sh
python3 "$ROOT/scripts-mac/patch_ars2_taskd.py" feeds/store/luci/taskd/files/tasks.init
python3 "$ROOT/scripts-mac/patch_xfrpc.py" feeds/packages/net/xfrpc/files/xfrpc.init feeds/packages/net/xfrpc/Makefile
python3 "$ROOT/scripts-mac/patch_cmake4.py" feeds/packages/libs/lzo/Makefile
python3 "$ROOT/scripts-mac/patch_cmake4.py" feeds/packages/utils/tini/Makefile
python3 "$ROOT/scripts-mac/patch_cmake4.py" feeds/packages/libs/libwebsockets/Makefile
python3 "$ROOT/scripts-mac/patch_cmake4.py" feeds/packages/utils/ttyd/Makefile
python3 "$ROOT/scripts-mac/patch_cmake4.py" feeds/luci/contrib/package/lucihttp/Makefile
python3 "$ROOT/scripts-mac/patch_cmake4.py" feeds/luci/libs/rpcd-mod-luci/Makefile
python3 "$ROOT/scripts-mac/patch_cmake4.py" feeds/luci/libs/rpcd-mod-rrdns/Makefile
python3 "$ROOT/scripts-mac/patch_tar_apk.py" feeds/packages/utils/tar/Makefile
python3 "$ROOT/scripts-mac/patch_gnutls_c23.py" feeds/packages/libs/gnutls/Makefile
CONTAINERD_MAKEFILE=feeds/packages/utils/containerd/Makefile
"$SED" -i 's/,containerd-stress//' "$CONTAINERD_MAKEFILE"
if grep -q 'PKG_INSTALL_DIR.*containerd-stress' "$CONTAINERD_MAKEFILE"; then
	echo "failed to remove containerd-stress from ARS2 image" >&2
	exit 1
fi
JELLYFIN=feeds/nas_luci/luci/luci-app-jellyfin/root/usr/libexec/istorec/jellyfin.sh
[ ! -f "$JELLYFIN" ] || python3 "$ROOT/scripts-mac/patch_jellyfin_rtk.py" "$JELLYFIN"

mkdir -p target/linux/armsr/files/arch/arm64/boot/dts/realtek
cp "$ROOT/rtd1296-ars2.dts" target/linux/armsr/files/arch/arm64/boot/dts/realtek/rtd1296-ars2.dts
sh "$ROOT/scripts-mac/mac_integrate.sh" all

mkdir -p target/linux/armsr/base-files/etc/dropbear target/linux/armsr/base-files/etc/apk/keys target/linux/armsr/base-files/etc/opkg/keys
cp "$ROOT/ref/ars2-apk-signing-public-key.pub" target/linux/armsr/base-files/etc/apk/keys/ars2-ci.pem
cp "$ROOT/ref/ars2-sysupgrade-signing-public-key.pub" target/linux/armsr/base-files/etc/opkg/keys/bbd9fa16c5b13031
mkdir -p target/linux/armsr/base-files/usr/share/ars2
cp "$ROOT/ref/openclash-runtime.lock" target/linux/armsr/base-files/usr/share/ars2/openclash-runtime.lock
KEYS=${ARS2_AUTHORIZED_KEYS:-}
if [ -n "$KEYS" ] && [ -f "$KEYS" ]; then
	cp "$KEYS" target/linux/armsr/base-files/etc/dropbear/authorized_keys
	chmod 600 target/linux/armsr/base-files/etc/dropbear/authorized_keys
else
	rm -f target/linux/armsr/base-files/etc/dropbear/authorized_keys
fi

CFG=target/linux/armsr/armv8/config-6.12
grep -q '^CONFIG_ARCH_REALTEK=y' "$CFG" || echo 'CONFIG_ARCH_REALTEK=y' >> "$CFG"
grep -q '^CONFIG_SERIAL_8250_DW=y' "$CFG" || echo 'CONFIG_SERIAL_8250_DW=y' >> "$CFG"

# shellcheck disable=SC2016
grep -q 'std=gnu11' tools/bc/Makefile || \
  "$SED" -i 's|^include $(INCLUDE_DIR)/host-build.mk|HOST_CFLAGS += -std=gnu11\n\ninclude $(INCLUDE_DIR)/host-build.mk|' tools/bc/Makefile

# shellcheck disable=SC2016
grep -q -- '--xattrs=no' include/package-pack.mk || \
  "$SED" -i 's|^\t  --files|\t  $(if $(findstring Darwin,$(HOST_OS)),--xattrs=no) \\\n\t  --files|' include/package-pack.mk

if grep -q 'bool "Use ccache" if DEVEL' config/Config-devel.in; then
	"$SED" -i 's|bool "Use ccache" if DEVEL|bool "Use ccache"|' config/Config-devel.in
fi

cat > .config <<'EOF'
CONFIG_TARGET_armsr=y
CONFIG_TARGET_armsr_armv8=y
CONFIG_TARGET_armsr_armv8_DEVICE_ars2=y
CONFIG_TARGET_ROOTFS_PARTSIZE=128
EOF
cat "$ROOT/istoreos-tree/config.fragment" >> .config
if [ -n "${CCACHE_DIR:-}" ]; then
	printf 'CONFIG_CCACHE_DIR="%s"\n' "$CCACHE_DIR" >> .config
fi
if [ -z "${GOLANG_EXTERNAL_BOOTSTRAP_ROOT:-}" ]; then
	if [ "$(uname)" = Linux ]; then
		GOLANG_EXTERNAL_BOOTSTRAP_ROOT=$(python3 "$ROOT/scripts/prepare_go.py")
		export GOLANG_EXTERNAL_BOOTSTRAP_ROOT
	elif command -v go >/dev/null 2>&1; then
		GOLANG_EXTERNAL_BOOTSTRAP_ROOT=$(go env GOROOT)
		export GOLANG_EXTERNAL_BOOTSTRAP_ROOT
	fi
fi
if [ -n "${GOLANG_EXTERNAL_BOOTSTRAP_ROOT:-}" ]; then
	cat >> .config <<EOF
# CONFIG_GOLANG_BUILD_BOOTSTRAP is not set
CONFIG_GOLANG_EXTERNAL_BOOTSTRAP_ROOT="$GOLANG_EXTERNAL_BOOTSTRAP_ROOT"
EOF
fi

SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$(git log -1 --format=%ct)}
export SOURCE_DATE_EPOCH
make defconfig

echo "=== ARS2 setup done ==="
grep -E 'ARCH_REALTEK|SERIAL_8250_DW' "$CFG"
