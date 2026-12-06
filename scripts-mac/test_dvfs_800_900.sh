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
policy=/sys/devices/system/cpu/cpufreq/policy0
regulator=
fail() { echo "FAIL: $*" >&2; exit 1; }

[ "$(cat "$policy/scaling_driver")" = cpufreq-dt ] || fail "not cpufreq-dt"
[ "$(cat "$policy/scaling_governor")" = userspace ] || fail "governor is not userspace"
# shellcheck disable=SC2046
set -- $(cat "$policy/scaling_available_frequencies")
[ "$#" -eq 2 ] && [ "$1" = 800000 ] && [ "$2" = 900000 ] || fail "unexpected OPP frequencies"
[ "$(cat "$policy/scaling_cur_freq")" = 800000 ] || fail "initial CPU frequency is not 800 MHz"
[ "$(cat /sys/kernel/debug/clk/scpu/clk_rate)" = 800000000 ] || fail "unexpected initial clock readback"

for candidate in /sys/class/regulator/regulator.*; do
	[ -f "$candidate/name" ] || continue
	[ "$(cat "$candidate/name")" = cpudvs ] && regulator=$candidate
done
[ -n "$regulator" ] || fail "cpudvs not found"
[ "$(cat "$regulator/microvolts")" = 1000000 ] || fail "initial DC2 is not 1000 mV"

echo 900000 > "$policy/scaling_setspeed"
[ "$(cat "$policy/scaling_cur_freq")" = 900000 ] || fail "900 MHz cpufreq readback failed"
[ "$(cat /sys/kernel/debug/clk/scpu/clk_rate)" = 900000000 ] || fail "900 MHz clock readback failed"
[ "$(cat "$regulator/microvolts")" = 900000 ] || fail "900 MHz DC2 is not 900 mV"
echo "PASS: 900 MHz / 900 mV"

echo 800000 > "$policy/scaling_setspeed"
[ "$(cat "$policy/scaling_cur_freq")" = 800000 ] || fail "800 MHz cpufreq readback failed"
[ "$(cat /sys/kernel/debug/clk/scpu/clk_rate)" = 800000000 ] || fail "800 MHz clock readback failed"
[ "$(cat "$regulator/microvolts")" = 875000 ] || fail "800 MHz DC2 is not 875 mV"
echo "PASS: 800 MHz / 875 mV"

critical=$(dmesg | grep -ciE "Kernel panic|BUG:|segfault|I/O error|controller timed out|wait pll ready timeout" || true)
[ "$critical" = 0 ] || fail "critical kernel log count: $critical"
echo "PASS: controlled 800/900 MHz DVFS round trip"
'
