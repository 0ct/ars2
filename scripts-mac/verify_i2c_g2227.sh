#!/bin/sh
set -eu

HOST=${ARS2_HOST:-192.168.100.1}
SSH_KEY=${ARS2_SSH_KEY:?set ARS2_SSH_KEY to the device SSH private key}

ssh -i "$SSH_KEY" \
	-o BatchMode=yes \
	-o ConnectTimeout=8 \
	-o LogLevel=ERROR \
	-o StrictHostKeyChecking=no \
	-o UserKnownHostsFile=/dev/null \
	"root@$HOST" '
set -eu
fail() { echo "FAIL: $*" >&2; exit 1; }

set -- /sys/bus/i2c/devices/*-0012
[ "$#" -eq 1 ] && [ -e "$1" ] || fail "expected exactly one G2227 I2C device"
driver=$(basename "$(readlink "$1/driver")")
[ "$driver" = ars2-g2227-readonly ] || fail "unexpected G2227 driver: $driver"
echo "i2c_device=${1##*/} driver=$driver"

version_line=$(dmesg | grep "G2227 version" | tail -1) || fail "missing G2227 probe log"
echo "$version_line"

found=0
for regulator in /sys/class/regulator/regulator.*; do
	[ -f "$regulator/name" ] || continue
	[ "$(cat "$regulator/name")" = cpudvs ] || continue
	found=1
	microvolts=$(cat "$regulator/microvolts")
	case "$microvolts" in *[!0-9]* | "") fail "invalid cpudvs voltage: $microvolts" ;; esac
	[ "$microvolts" -ge 800000 ] && [ "$microvolts" -le 1187500 ] || fail "cpudvs outside table: $microvolts"
	[ $(((microvolts - 800000) % 12500)) -eq 0 ] || fail "cpudvs is not a 12.5 mV step: $microvolts"
	selector=$(((microvolts - 800000) / 12500))
	echo "cpudvs_microvolts=$microvolts selector=$selector"
done
[ "$found" -eq 1 ] || fail "cpudvs regulator not found"
grep "cpudvs" /sys/kernel/debug/regulator/regulator_summary || fail "cpudvs missing from regulator_summary"

scpu=$(cat /sys/kernel/debug/clk/scpu/clk_rate)
[ "$scpu" = 800000000 ] || fail "unexpected SCPU rate: $scpu"
echo "scpu_hz=$scpu"

sata_crc=$(smartctl -a /dev/sda | awk "\$1 == 199 {print \$10}")
[ "$sata_crc" = 0 ] || fail "unexpected SATA CRC count: $sata_crc"
echo "sata_crc=$sata_crc"

jellyfin=starting
attempt=0
while [ "$attempt" -lt 24 ]; do
	jellyfin=$(docker inspect -f "{{.State.Health.Status}}" jellyfin 2>/dev/null || true)
	[ "$jellyfin" = healthy ] && break
	sleep 5
	attempt=$((attempt + 1))
done
[ "$jellyfin" = healthy ] || fail "Jellyfin health after 120 seconds: $jellyfin"
echo "jellyfin_health=$jellyfin"

critical=$(dmesg | grep -ciE "Kernel panic|BUG:|segfault|I/O error|controller timed out" || true)
[ "$critical" = 0 ] || fail "critical kernel log count: $critical"
echo "critical_dmesg_count=$critical"

for interface in eth0 eth1; do
	echo "$interface errors rx=$(cat /sys/class/net/$interface/statistics/rx_errors) tx=$(cat /sys/class/net/$interface/statistics/tx_errors)"
done

echo "PASS: read-only I2C/G2227 candidate validation"
'
