#!/bin/sh
set -eu

DISK=${1:-/dev/sda}
PART=${2:-/sys/class/block/sda2}

[ -b "$DISK" ] || { echo "missing block device: $DISK" >&2; exit 1; }
[ -r "$PART/start" ] && [ -r "$PART/size" ] || {
	echo "missing partition geometry: $PART" >&2
	exit 1
}
[ -r "/sys/class/block/$(basename "$DISK")/size" ] || {
	echo "missing disk geometry: $DISK" >&2
	exit 1
}

SDA_SIZE=$(cat "/sys/class/block/$(basename "$DISK")/size")
PART_START=$(cat "$PART/start")
PART_SIZE=$(cat "$PART/size")
case "$SDA_SIZE:$PART_START:$PART_SIZE" in
	*[!0-9:]*|:*|*::*|*:) echo "invalid sector geometry" >&2; exit 1 ;;
esac

PART_END=$((PART_START + PART_SIZE))
MARK_BASE=$((PART_END + 32))
SAFE_END=$((SDA_SIZE - 2048))
[ "$PART_END" -gt "$PART_START" ] && [ "$MARK_BASE" -gt "$PART_END" ] && \
	[ "$((MARK_BASE + 80))" -lt "$SAFE_END" ] || {
	echo "refusing read: marker area is not safely outside sda2/end reserve" >&2
	exit 1
}

printf 'disk=%s sectors=%s partition_start=%s partition_size=%s marker_base=%s\n' \
	"$DISK" "$SDA_SIZE" "$PART_START" "$PART_SIZE" "$MARK_BASE"

for n in 0 1 2 3 4; do
	printf 'marker[%s]: ' "$n"
	dd if="$DISK" bs=512 skip=$((MARK_BASE + n)) count=1 2>/dev/null | tr '\000' ' ' | sed 's/[[:space:]]*$//'
	done

printf '%s\n' '--- captured dmesg (marker_base + 16, up to 64 sectors) ---'
dd if="$DISK" bs=512 skip=$((MARK_BASE + 16)) count=64 2>/dev/null | tr '\000' '\n' | sed '/^[[:space:]]*$/d'
