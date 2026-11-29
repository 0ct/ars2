#!/bin/sh
# patch_kernel_hdr.sh — 把 25.12 arm64 kernel 头修补成 Realtek U-Boot 2015.07 可接受的裸 Image
#
# 背景：Realtek bootm 拒绝 EFI-stub 头（TTL 日志 "Wrong Image Format for bootm command"）。
# 官方 4.9 与 rescue 4.4 内核均为：code0=B 指令、text_offset=0x280000、res5=0。
# 本脚本对 kernel 做三处二进制修补（6.12 head.S 不读 text_offset，改动对内核自身无影响）：
#   1) code0(offset 0, 4B): 0xFA405A4D(MZ/ccmp) -> b <code1 的原跳转目标>（内核真实入口）
#   2) text_offset(offset 8, 8B): 0 -> 0x280000
#   3) res5(offset 0x3C, 4B): 0x40(PE 头偏移) -> 0
#
# 用法: sh patch_kernel_hdr.sh [src] [dst]
# 注意：跳转目标从 code1 现场解码，内核重编后脚本仍适用。
set -e

SRC=${1:-/root/istoreos/bin/targets/armsr/armv8/istoreos-armsr-armv8-generic-kernel.bin}
DST=${2:-${ARS2_WIN:?set ARS2_WIN to the workspace path}/output/ars2-25.12-kernel-hdrfix.bin}

[ -f "$SRC" ] || { echo "src missing: $SRC"; exit 1; }
cp "$SRC" "$DST"

# --- 1) code0 = b <code1 的目标> ---
set -- $(dd if="$SRC" bs=1 skip=4 count=4 2>/dev/null | od -An -tx1)
[ $# -eq 4 ] || { echo "cannot read code1"; exit 1; }
w1=$(( 0x$4$3$2$1 ))
[ $(( w1 & 0xFC000000 )) -eq $(( 0x14000000 )) ] || { echo "code1 is not a B instruction: $(printf 0x%08x $w1)"; exit 1; }
imm=$(( w1 & 0x3FFFFFF ))
[ $(( imm & 0x2000000 )) -ne 0 ] && imm=$(( imm - 0x4000000 ))
target=$(( 4 + imm * 4 ))
w0=$(( 0x14000000 | (target / 4) ))
printf "\x$(printf %02x $(( w0 & 255 )))\x$(printf %02x $(( (w0 >> 8) & 255 )))\x$(printf %02x $(( (w0 >> 16) & 255 )))\x$(printf %02x $(( (w0 >> 24) & 255 )))" \
  | dd of="$DST" bs=1 seek=0 conv=notrunc 2>/dev/null

# --- 2) text_offset = 0x280000 ---
printf '\x00\x00\x28\x00\x00\x00\x00\x00' | dd of="$DST" bs=1 seek=8 conv=notrunc 2>/dev/null

# --- 3) res5 = 0 ---
printf '\x00\x00\x00\x00' | dd of="$DST" bs=1 seek=60 conv=notrunc 2>/dev/null

# --- 验证 ---
echo "entry target: $(printf 0x%x $target)"
echo "diff bytes vs orig: $(cmp -l "$SRC" "$DST" | wc -l) (expect <= 16)"
xxd "$DST" | head -4
sha256sum "$DST"
