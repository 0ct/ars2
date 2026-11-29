#!/bin/sh
set -eu

DEV=${1:-/dev/mmcblk0}
BASE=98304
BASE_BYTES=$((BASE * 512))
END_BYTES=$((BASE_BYTES + 80 * 512))
KERNEL_END=33264640
GOLD_RESCUE_START=100663296

[ -b "$DEV" ] || { echo "missing block device: $DEV" >&2; exit 1; }
[ "$BASE_BYTES" -ge "$KERNEL_END" ] && [ "$END_BYTES" -lt "$GOLD_RESCUE_START" ] || {
	echo "refusing read: diagnostic range overlaps a protected region" >&2
	exit 1
}

printf 'device=%s marker_base_sector=%s byte_range=0x%08x-0x%08x\n' \
	"$DEV" "$BASE" "$BASE_BYTES" "$END_BYTES"
for n in 0 1 2 8; do
	printf 'marker[%s]:\n' "$n"
	dd if="$DEV" bs=512 skip=$((BASE + n)) count=1 2>/dev/null | strings -n 6
done
printf '%s\n' '--- captured dmesg strings (up to 64 sectors) ---'
dd if="$DEV" bs=512 skip=$((BASE + 16)) count=64 2>/dev/null | strings -n 6
