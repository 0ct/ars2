# shellcheck shell=sh
# shellcheck disable=SC2034,SC2154,SC3043
REQUIRE_IMAGE_METADATA=1
REQUIRE_IMAGE_SIGNATURE=1
RAMFS_COPY_BIN="sha256sum cmp hexdump df head tr cut sed jshn uci ucert usign"
RAMFS_COPY_DATA="/etc/opkg/keys/*"

ARS2_DIR=/tmp/ars2-upgrade
ARS2_DISK=/dev/mmcblk0
ARS2_ROOT=/dev/mmcblk0p1
ARS2_ROOT_SECTORS=262128
ARS2_KERNEL_SECTOR=69632
ARS2_DTB_SECTOR=13185
ARS2_TABLE_SECTOR=12544
ARS2_KERNEL_MAX=33554432
ARS2_KERNEL_SIZE=21672448
ARS2_KERNEL_END=100663296
ARS2_DTB_MAX=16384

ars2_error() {
	v "ARS2: $*"
	return 1
}

ars2_upgrade_fatal() {
	v "ARS2: upgrade failed, not rebooting: $*"
	while :; do
		sleep 3600
	done
}

ars2_hex() {
	dd if="$1" bs=1 skip="$2" count="$3" 2>/dev/null | hexdump -v -e "$4"
}

ars2_size() {
	local n
	n=$(wc -c < "$1") || return 1
	echo $((n))
}

ars2_u32() {
	local v
	v=$(dd if="$1" bs=1 skip="$2" count=4 2>/dev/null | hexdump -v -e '1/4 "%u"') || return 1
	[ -n "$v" ] || return 1
	echo "$v"
}

ars2_u64() {
	local lo hi
	lo=$(ars2_u32 "$1" "$2") || return 1
	hi=$(ars2_u32 "$1" $(($2 + 4))) || return 1
	echo $((hi * 4294967296 + lo))
}

ars2_sha() {
	sha256sum "$1" | awk '{print $1}'
}

ars2_write_u32() {
	local file="$1" off="$2" value="$3" octets
	octets=$(printf '\\%03o\\%03o\\%03o\\%03o' \
		$((value & 255)) $(((value >> 8) & 255)) \
		$(((value >> 16) & 255)) $(((value >> 24) & 255)))
	printf '%b' "$octets" | dd of="$file" bs=1 seek="$off" conv=notrunc 2>/dev/null
}

ars2_write_sha() {
	local file="$1" off="$2" hash="$3" i byte octets
	i=0
	while [ "$i" -lt 64 ]; do
		byte=$(echo "$hash" | cut -c$((i + 1))-$((i + 2)))
		octets=$(printf '\\%03o' $((0x$byte)))
		printf '%b' "$octets"
		i=$((i + 2))
	done | dd of="$file" bs=1 seek="$off" conv=notrunc 2>/dev/null
}

ars2_table_checksum() {
	dd if="$1" bs=1 skip=12 count=484 2>/dev/null | hexdump -v -e '1/1 "%u\n"' | awk '{ s += $1 } END { print s % 4294967296 }'
}

ars2_table_validate() {
	local table="$1" stored actual offset i type
	[ "$(ars2_size "$table")" = 512 ] || return 1
	[ "$(ars2_hex "$table" 0 8 '8/1 "%c"')" = "VERONA__" ] || return 1
	[ "$(ars2_u32 "$table" 12)" = 2 ] || return 1
	[ "$(ars2_u32 "$table" 20)" = 512 ] || return 1
	[ "$(ars2_u32 "$table" 24)" = 144 ] || return 1
	[ "$(ars2_u32 "$table" 28)" = 320 ] || return 1
	stored=$(ars2_u32 "$table" 8)
	actual=$(ars2_table_checksum "$table")
	[ "$stored" = "$actual" ] || return 1
	i=0
	for type in 32770 32771 32772 32773 32775; do
		[ "$(ars2_hex "$table" $((176 + i * 64)) 2 '1/2 "%04x"')" = "$(printf '%04x' "$type")" ] || return 1
		i=$((i + 1))
	done
	offset=$(ars2_u64 "$table" 186)
	[ "$offset" = 35651584 ] || return 1
	offset=$(ars2_u64 "$table" 314)
	[ "$offset" = 6750720 ] || return 1
	return 0
}

ars2_check_hash() {
	local file="$1" expected="$2" size="$3"
	[ "$(ars2_size "$file")" = "$size" ] || return 1
	[ "$(ars2_sha "$file")" = "$expected" ] || return 1
}

ars2_check_certificate_time() {
	local cert="$1" dump now validfrom value
	dump=$(ucert -D -c "$cert") || return 1
	validfrom=$(printf '%s\n' "$dump" | sed -n 's/.*"validfrom":[[:space:]]*\([0-9][0-9]*\).*/\1/p')
	[ -n "$validfrom" ] || {
		v "ARS2: certificate validfrom is missing"
		return 1
	}
	now=$(date +%s) || return 1
	case "$now" in ''|*[!0-9]*) return 1;; esac
	for value in $validfrom; do
		[ "$now" -ge "$value" ] || {
			v "ARS2: system time is before certificate validfrom $value; synchronize the clock"
			return 1
		}
	done
	return 0
}

ars2_check_image_signature() {
	local image="$1"
	fwtool -q -s /tmp/sysupgrade.ucert "$image" || return 1
	ars2_check_certificate_time /tmp/sysupgrade.ucert || return 1
	fwtool_check_signature "$image"
}

ars2_prepare_image() {
	local image="$1" dir="$ARS2_DIR" need free value
	local ksize dsize rsize ksha dsha rsha old_klen old_dlen checksum
	[ "$(board_name)" = "linkease,ars2" ] || return 1
	[ -f "$image" ] || return 1
	grep -q 'root=/dev/mmcblk0p1\([[:space:]]\|$\)' /proc/cmdline || return 1
	[ -b "$ARS2_DISK" ] && [ -b "$ARS2_ROOT" ] && [ -b /dev/mmcblk0p3 ] || return 1
	[ "$(cat /sys/class/block/mmcblk0p1/start)" = 262144 ] || return 1
	[ "$(cat /sys/class/block/mmcblk0p1/size)" = "$ARS2_ROOT_SECTORS" ] || return 1
	[ "$(ars2_hex "$ARS2_DISK" 510 2 '1/1 "%02x"')" = "55aa" ] || return 1
	[ "$(ars2_u32 "$ARS2_DISK" 454)" = 262144 ] || return 1
	[ "$(ars2_u32 "$ARS2_DISK" 458)" = "$ARS2_ROOT_SECTORS" ] || return 1
	awk '$1 == "/dev/mmcblk0p3" && $2 == "/overlay" && $3 == "ext4" { ok=1 } END { exit !ok }' /proc/mounts || return 1

	rm -rf "$dir"
	mkdir -p "$dir" || return 1
	tar -tf "$image" > "$dir/tar.list" || return 1
	awk '
		BEGIN {
			prefix="sysupgrade-ars2/"; allowed[prefix]=1
			split("CONTROL kernel dtb root manifest.json", names, " ")
			for (i in names) allowed[prefix names[i]]=1
		}
		!($0 in allowed) { bad=1 }
		++seen[$0] > 1 { bad=1 }
		END {
			for (i in allowed) if (!(i in seen)) bad=1
			exit bad ? 1 : 0
		}
	' "$dir/tar.list" || return 1

	ars2_check_image_signature "$image" || return 1
	fwtool_check_image "$image" || return 1
	fwtool -q -i "$dir/metadata.json" "$image" || return 1
	# shellcheck source=/dev/null
	. /usr/share/libubox/jshn.sh
	json_load "$(cat "$dir/metadata.json")" || return 1
	json_get_var value ars2_layout
	[ "$value" = 1 ] || return 1
	json_select version || return 1
	json_get_var value target
	[ "$value" = "armsr/armv8" ] || return 1
	json_get_var value board
	[ "$value" = "ars2" ] || return 1
	json_select ..

	tar -xOf "$image" sysupgrade-ars2/CONTROL > "$dir/CONTROL" || return 1
	[ "$(cat "$dir/CONTROL")" = "BOARD=ars2" ] || return 1
	tar -xOf "$image" sysupgrade-ars2/manifest.json > "$dir/manifest.json" || return 1
	json_load "$(cat "$dir/manifest.json")" || return 1
	json_get_vars layout kernel_offset kernel_size kernel_sha256 dtb_offset dtb_size dtb_sha256 root_size root_sha256 fwtable_offset
	[ "$layout" = 1 ] && [ "$kernel_offset" = 35651584 ] && [ "$dtb_offset" = 6750720 ] && [ "$fwtable_offset" = 6422528 ] || return 1
	[ "$root_size" = 134209536 ] || return 1
	for value in "$kernel_size" "$dtb_size" "$root_size"; do
		case "$value" in ''|*[!0-9]*) return 1;; esac
	done
	[ "$kernel_size" = "$ARS2_KERNEL_SIZE" ] || return 1
	[ $((kernel_offset + kernel_size)) -le "$ARS2_KERNEL_END" ] || return 1
	[ "$dtb_size" -gt 0 ] && [ "$dtb_size" -le "$ARS2_DTB_MAX" ] || return 1
	[ $((dtb_offset + (dtb_size + 511) / 512 * 512)) -le "$kernel_offset" ] || return 1
	ksize="$kernel_size"; dsize="$dtb_size"; rsize="$root_size"
	ksha="$kernel_sha256"; dsha="$dtb_sha256"; rsha="$root_sha256"

	need=$(( (ksize + dsize + rsize) * 3 / 1024 + 65536 ))
	free=$(df -Pk /tmp | awk 'END { print $4 }')
	[ "$free" -ge "$need" ] || return 1

	tar -xOf "$image" sysupgrade-ars2/kernel > "$dir/kernel" || return 1
	tar -xOf "$image" sysupgrade-ars2/dtb > "$dir/dtb" || return 1
	tar -xOf "$image" sysupgrade-ars2/root > "$dir/root" || return 1
	ars2_check_hash "$dir/kernel" "$ksha" "$ksize" || return 1
	ars2_check_hash "$dir/dtb" "$dsha" "$dsize" || return 1
	ars2_check_hash "$dir/root" "$rsha" "$rsize" || return 1
	[ "$(ars2_hex "$dir/kernel" 56 4 '4/1 "%02x"')" = "41524d64" ] || return 1
	[ "$(ars2_u64 "$dir/kernel" 8)" = 2621440 ] || return 1
	[ "$(ars2_u32 "$dir/kernel" 60)" = 0 ] || return 1
	value=$(ars2_u32 "$dir/kernel" 0)
	[ $((value & 0xfc000000)) -eq $((0x14000000)) ] || return 1
	[ "$(ars2_hex "$dir/dtb" 0 4 '4/1 "%02x"')" = "d00dfeed" ] || return 1
	[ "$(ars2_hex "$dir/root" 0 4 '4/1 "%02x"')" = "68737173" ] || return 1
	dd if="$dir/dtb" of="$dir/dtb.pad" bs=512 conv=sync 2>/dev/null || return 1
	[ "$(ars2_size "$dir/dtb.pad")" = $(( (dsize + 511) / 512 * 512 )) ] || return 1

	dd if="$ARS2_DISK" of="$dir/fwtable.old" bs=512 skip="$ARS2_TABLE_SECTOR" count=1 2>/dev/null || return 1
	ars2_table_validate "$dir/fwtable.old" || return 1
	old_klen=$(ars2_u32 "$dir/fwtable.old" 194)
	old_dlen=$(ars2_u32 "$dir/fwtable.old" 322)
	[ "$ksize" = "$(ars2_u32 "$dir/fwtable.old" 198)" ] || return 1
	[ "$old_klen" -gt 0 ] && [ "$old_klen" -le "$ARS2_KERNEL_MAX" ] && [ "$old_dlen" -gt 0 ] && [ "$old_dlen" -le "$ARS2_DTB_MAX" ] || return 1
	[ $((35651584 + old_klen)) -le "$ARS2_KERNEL_END" ] || return 1
	[ $((6750720 + (old_dlen + 511) / 512 * 512)) -le 35651584 ] || return 1
	dd if="$ARS2_DISK" bs=512 skip="$ARS2_KERNEL_SECTOR" count=$(( (old_klen + 511) / 512 )) 2>/dev/null | head -c "$old_klen" > "$dir/kernel.backup" || return 1
	dd if="$ARS2_DISK" bs=512 skip="$ARS2_DTB_SECTOR" count=$(( (old_dlen + 511) / 512 )) 2>/dev/null | head -c "$old_dlen" > "$dir/dtb.backup" || return 1
	[ "$(ars2_size "$dir/kernel.backup")" = "$old_klen" ] && [ "$(ars2_size "$dir/dtb.backup")" = "$old_dlen" ] || return 1

	cp "$dir/fwtable.old" "$dir/fwtable.bad" || return 1
	checksum=$(ars2_u32 "$dir/fwtable.old" 8)
	ars2_write_u32 "$dir/fwtable.bad" 8 $(( (checksum + 1) % 4294967296 )) || return 1
	cp "$dir/fwtable.old" "$dir/fwtable.new" || return 1
	ars2_write_u32 "$dir/fwtable.new" 194 "$ksize" || return 1
	ars2_write_sha "$dir/fwtable.new" 202 "$ksha" || return 1
	ars2_write_u32 "$dir/fwtable.new" 322 "$dsize" || return 1
	ars2_write_sha "$dir/fwtable.new" 330 "$dsha" || return 1
	checksum=$(ars2_table_checksum "$dir/fwtable.new")
	ars2_write_u32 "$dir/fwtable.new" 8 "$checksum" || return 1
	ars2_table_validate "$dir/fwtable.new" || return 1
	[ "$(ars2_u32 "$dir/fwtable.new" 194)" = "$ksize" ] || return 1
	[ "$(ars2_u32 "$dir/fwtable.new" 322)" = "$dsize" ] || return 1
	[ "$(ars2_hex "$dir/fwtable.new" 202 32 '32/1 "%02x"')" = "$ksha" ] || return 1
	[ "$(ars2_hex "$dir/fwtable.new" 330 32 '32/1 "%02x"')" = "$dsha" ] || return 1

	cmp -l "$dir/fwtable.old" "$dir/fwtable.new" > "$dir/fwtable.diff"
	[ "$?" -le 1 ] || return 1
	awk 'BEGIN { ok=1 }
		{ p=$1; if (!((p>=9 && p<=12) || (p>=195 && p<=198) || (p>=203 && p<=234) || (p>=323 && p<=326) || (p>=331 && p<=362))) ok=0 }
		END { exit !ok }' "$dir/fwtable.diff" || return 1
	return 0
}

ars2_write_verify() {
	local file="$1" device="$2" sector="$3" sectors="$4" expected="$5"
	ars2_sha "$file" | grep -qx "$expected" || return 1
	v "ARS2: writing $file to $device sector $sector ($sectors sectors)"
	dd if="$file" of="$device" bs=512 seek="$sector" count="$sectors" conv=notrunc,fsync 2>/dev/null || return 1
	sync
	dd if="$device" bs=512 skip="$sector" count="$sectors" 2>/dev/null | sha256sum | awk '{print $1}' | grep -qx "$expected" || return 1
	v "ARS2: verified $device sector $sector"
}

platform_pre_upgrade() {
	local path
	[ "$(board_name)" = "linkease,ars2" ] || ars2_upgrade_fatal "wrong board"
	[ -d /overlay/upper ] || ars2_upgrade_fatal "overlay is unavailable"
	for path in \
		etc/init.d/ars2-apk-overlay \
		etc/init.d/ars2-net-performance \
		etc/rc.d/S19ars2-net-performance \
		lib/upgrade/ars2.sh \
		usr/sbin/ars2-ota \
		usr/lib/lua/luci/controller/ars2_ota.lua \
		usr/lib/lua/luci/view/ars2_ota.htm \
		www/luci-static/quickstart/app.js \
		www/luci-static/quickstart/index.js \
		usr/lib/lua/luci/controller/istore_backend.lua \
		usr/lib/lua/luci/view/quickstart/main.htm; do
		rm -f "/overlay/upper/$path" || ars2_upgrade_fatal "failed to remove stale $path"
	done
	sync
}

platform_check_image() {
	[ "$#" -eq 1 ] || return 74
	[ "${SAVE_CONFIG:-1}" = 1 ] || {
		v "ARS2: disabling Keep settings is unsupported"
		return 74
	}
	ars2_prepare_image "$1" && return 0
	return 74
}

platform_do_upgrade() {
	local dir="$ARS2_DIR"
	[ "$(board_name)" = "linkease,ars2" ] || ars2_upgrade_fatal "wrong board"
	[ -n "$UPGRADE_BACKUP" ] || ars2_upgrade_fatal "Keep settings is required"
	ars2_prepare_image "$1" || ars2_upgrade_fatal "image validation failed"

	ars2_write_verify "$dir/fwtable.bad" "$ARS2_DISK" "$ARS2_TABLE_SECTOR" 1 "$(ars2_sha "$dir/fwtable.bad")" || ars2_upgrade_fatal "failed to invalidate the old firmware table"
	ars2_write_verify "$dir/root" "$ARS2_ROOT" 0 "$ARS2_ROOT_SECTORS" "$root_sha256" || ars2_upgrade_fatal "rootfs write failed"
	ars2_write_verify "$dir/dtb.pad" "$ARS2_DISK" "$ARS2_DTB_SECTOR" "$(( (dtb_size + 511) / 512 ))" "$(ars2_sha "$dir/dtb.pad")" || ars2_upgrade_fatal "DTB write failed"
	ars2_write_verify "$dir/kernel" "$ARS2_DISK" "$ARS2_KERNEL_SECTOR" "$((kernel_size / 512))" "$kernel_sha256" || ars2_upgrade_fatal "kernel write failed"
	ars2_write_verify "$dir/fwtable.new" "$ARS2_DISK" "$ARS2_TABLE_SECTOR" 1 "$(ars2_sha "$dir/fwtable.new")" || ars2_upgrade_fatal "firmware table commit failed"
	sync || ars2_upgrade_fatal "final sync failed"
	return 0
}
