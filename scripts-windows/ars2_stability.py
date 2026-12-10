#!/usr/bin/env python3
import argparse
import json
import subprocess
import tempfile
import time
from pathlib import Path


REMOTE = r'''printf 'boot_id=%s\n' "$(cat /proc/sys/kernel/random/boot_id)"
printf 'uptime_seconds=%s\n' "$(cut -d' ' -f1 /proc/uptime)"
printf 'load=%s\n' "$(cut -d' ' -f1-3 /proc/loadavg)"
printf 'mem_available_kb=%s\n' "$(awk '/MemAvailable/{print $2}' /proc/meminfo)"
printf 'temperature_mc=%s\n' "$(cat /sys/class/thermal/thermal_zone0/temp)"
printf 'cpufreq_governor=%s\n' "$(cat /sys/devices/system/cpu/cpufreq/policy0/scaling_governor 2>/dev/null)"
printf 'scpu_hz=%s\n' "$(cat /sys/kernel/debug/clk/scpu/clk_rate)"
for d in /sys/class/regulator/regulator.*; do
 [ "$(cat "$d/name")" = cpudvs ] && printf 'cpudvs_uv=%s\n' "$(cat "$d/microvolts")"
done
for n in eth0 eth1; do
 printf '%s_rx_errors=%s\n' "$n" "$(cat /sys/class/net/$n/statistics/rx_errors)"
 printf '%s_tx_errors=%s\n' "$n" "$(cat /sys/class/net/$n/statistics/tx_errors)"
 printf '%s_rx_dropped=%s\n' "$n" "$(cat /sys/class/net/$n/statistics/rx_dropped)"
 printf '%s_tx_dropped=%s\n' "$n" "$(cat /sys/class/net/$n/statistics/tx_dropped)"
done
printf 'sata_crc=%s\n' "$(
 sata=
 for disk in /sys/block/sd*; do
  [ -f "$disk/device/model" ] || continue
  case "$(cat "$disk/device/model")" in *QW521*) sata=${disk##*/}; break;; esac
done
 [ -n "$sata" ] && smartctl -a "/dev/$sata" | awk '$1 == 199 {print $10}'
)"
printf 'jellyfin_health=%s\n' "$(docker inspect -f '{{.State.Health.Status}}' jellyfin 2>/dev/null)"
printf 'critical_dmesg_count=%s\n' "$(dmesg | grep -ciE 'Kernel panic|BUG:|segfault|I/O error|controller timed out|wait pll ready timeout')"'''


def arguments():
    parser = argparse.ArgumentParser(description="Read-only ARS2 stability monitor")
    parser.add_argument("--host", default="192.168.100.1")
    parser.add_argument("--key", required=True, help="SSH private key path")
    parser.add_argument("--output", default="ars2-stability.jsonl")
    parser.add_argument("--duration", type=float, default=86400, help="seconds")
    parser.add_argument("--interval", type=float, default=300, help="seconds")
    parser.add_argument("--once", action="store_true")
    return parser.parse_args()


BASELINE_KEYS = ("boot_id", "scpu_hz", "cpudvs_uv", "cpufreq_governor")


def validate(record, baseline):
    for key in BASELINE_KEYS:
        if not record.get(key):
            raise RuntimeError(f"missing {key}")
        if record[key] != baseline[key]:
            raise RuntimeError(f"unexpected {key} change")
    if record["cpufreq_governor"] != "userspace":
        raise RuntimeError("unexpected cpufreq governor")
    if record.get("sata_crc") != "0":
        raise RuntimeError("SATA CRC increased or missing")
    if record.get("critical_dmesg_count") != "0":
        raise RuntimeError("critical kernel log appeared")
    if record.get("jellyfin_health") != "healthy":
        raise RuntimeError("Jellyfin is not healthy")


def run(args, ssh, output):
    preflight = subprocess.run(
        ssh + ["sh -n"], input=REMOTE.encode("utf-8"), capture_output=True
    )
    if preflight.returncode:
        error = preflight.stderr.decode("utf-8", errors="replace").strip()
        raise SystemExit(f"remote shell preflight failed: {error}")
    start = time.time()
    end = start + args.duration
    baseline = None
    failures = 0
    sample = 0
    with output.open("a", buffering=1, encoding="utf-8") as log:
        while True:
            sample += 1
            record = {"sample": sample, "local_time": time.time()}
            try:
                result = subprocess.run(
                    ssh + [REMOTE], text=True, capture_output=True, timeout=25
                )
                record["ssh_status"] = result.returncode
                record["ssh_stderr"] = result.stderr.strip()
                if result.returncode:
                    raise RuntimeError(
                        f"ssh exited {result.returncode}: {result.stderr.strip()}"
                    )
                for line in result.stdout.splitlines():
                    if "=" in line:
                        key_name, value = line.split("=", 1)
                        record[key_name] = value
                if baseline is None:
                    baseline = {key: record.get(key) for key in BASELINE_KEYS}
                    record["baseline_boot_id"] = baseline["boot_id"]
                failures = 0
                record["reachable"] = True
            except Exception as exc:
                failures += 1
                record["reachable"] = False
                record["error"] = str(exc)
                record["consecutive_failures"] = failures
            log.write(json.dumps(record, sort_keys=True) + "\n")
            print(json.dumps(record, sort_keys=True), flush=True)
            if record.get("reachable"):
                validate(record, baseline)
            elif args.once:
                raise SystemExit("one read-only ARS2 sample failed")
            elif failures >= 3:
                raise SystemExit("device unreachable for three consecutive samples")
            if args.once:
                print("PASS: one read-only ARS2 sample", flush=True)
                return
            remaining = end - time.time()
            if remaining <= 0:
                break
            time.sleep(min(args.interval, remaining))
    print("PASS: ARS2 stability sampling completed", flush=True)


def main():
    args = arguments()
    if args.duration <= 0 or args.interval <= 0:
        raise SystemExit("duration and interval must be positive")
    key = str(Path(args.key).expanduser())
    output = Path(args.output).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ars2-stability-") as directory:
        ssh = [
            "ssh", "-o", "LogLevel=ERROR", "-o", "StrictHostKeyChecking=no",
            "-o", f"UserKnownHostsFile={Path(directory) / 'known_hosts'}",
            "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-i", key,
            f"root@{args.host}",
        ]
        run(args, ssh, output)


if __name__ == "__main__":
    main()
