#!/bin/sh
BB=/root/istoreos/build_dir/target-aarch64_generic_musl/root-armsr/bin/busybox
TC=$(ls -d /root/istoreos/staging_dir/toolchain-aarch64*/bin | head -1)
RE=$TC/aarch64-openwrt-linux-musl-readelf
ls -la "$BB"
echo "=== 25.12 busybox notes/properties ==="
"$RE" -n "$BB" | head -15
echo "=== program headers 关键项 ==="
"$RE" -lW "$BB" | grep -E 'GNU_PROPERTY|GNU_STACK|INTERP|LOAD' | head -8
echo "=== 内核 BTI/PAC 配置 ==="
grep -E 'CONFIG_ARM64_BTI|CONFIG_ARM64_PTR_AUTH|CONFIG_ARM64_MTE' /root/istoreos/build_dir/target-aarch64_generic_musl/linux-armsr_armv8/linux-6.12.94/.config
