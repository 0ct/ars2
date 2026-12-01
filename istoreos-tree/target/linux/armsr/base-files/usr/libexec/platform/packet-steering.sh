#!/bin/sh
# shellcheck shell=sh
set -eu

mode=${1:-0}
flows=$(uci -q get network.globals.steering_flows || true)
case "$flows" in
	''|*[!0-9]*) flows=32768 ;;
esac

for dev in eth0 eth1; do
	[ -d "/sys/class/net/$dev" ] || continue
	case "$mode" in
		0)
			cpus=0
			irq_cpus=f
			global_flows=0
			queue_flows=0
			;;
		2)
			cpus=e
			irq_cpus=1
			global_flows=0
			queue_flows=$flows
			;;
		*)
			cpus=1
			irq_cpus=f
			global_flows=$flows
			queue_flows=$flows
			;;
	esac

	echo "$global_flows" > "/proc/sys/net/core/rps_sock_flow_entries"
	echo "$cpus" > "/sys/class/net/$dev/queues/rx-0/rps_cpus"
	echo "$queue_flows" > "/sys/class/net/$dev/queues/rx-0/rps_flow_cnt"

	irq=$(awk -v name="$dev" '$NF == name { sub(":$", "", $1); print $1; exit }' /proc/interrupts)
	[ -z "$irq" ] || echo "$irq_cpus" > "/proc/irq/$irq/smp_affinity"
done
