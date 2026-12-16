#!/usr/bin/env python3
import argparse
import json
import re
import statistics
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path


INTERFACE_COUNTERS = ("rx_errors", "tx_errors", "rx_dropped", "tx_dropped")
SOFTNET_COUNTERS = ("dropped", "time_squeeze", "received_rps", "flow_limit")
SOFTNET_COLUMNS = {"dropped": 1, "time_squeeze": 2, "received_rps": 7, "flow_limit": 8}


class DeviceUnreachable(RuntimeError):
    pass


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def probe_script(interfaces):
    for interface in interfaces:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", interface):
            raise ValueError(f"invalid interface name: {interface}")
    names = " ".join(interfaces)
    return f'''awk '{{print "softnet " $0}}' /proc/net/softnet_stat
for n in {names}; do
 for c in rx_errors tx_errors rx_dropped tx_dropped; do
  printf 'interface %s %s ' "$n" "$c"
  cat "/sys/class/net/$n/statistics/$c"
 done
 for q in /sys/class/net/$n/queues/rx-*; do
  [ -f "$q/rps_cpus" ] || continue
  printf 'rps %s %s ' "$n" "${{q##*/}}"
  cat "$q/rps_cpus"
 done
 for q in /sys/class/net/$n/queues/tx-*; do
  [ -f "$q/xps_cpus" ] || continue
  printf 'xps %s %s ' "$n" "${{q##*/}}"
  cat "$q/xps_cpus"
 done
done'''


def parse_softnet(text):
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        columns = line.split()
        if len(columns) <= max(SOFTNET_COLUMNS.values()):
            raise ValueError("softnet row has missing fields")
        try:
            values = {
                name: int(columns[index], 16)
                for name, index in SOFTNET_COLUMNS.items()
            }
        except ValueError as exc:
            raise ValueError("softnet row contains a non-hexadecimal counter") from exc
        rows.append({"cpu": len(rows), **values})
    if not rows:
        raise ValueError("missing softnet counters")
    return rows


def parse_probe(text, interfaces):
    softnet_lines = []
    snapshot = {
        "interfaces": {interface: {} for interface in interfaces},
        "rps": {interface: {} for interface in interfaces},
        "xps": {interface: {} for interface in interfaces},
    }
    for line in text.splitlines():
        if not line.strip():
            continue
        fields = line.split()
        kind = fields[0]
        if kind == "softnet" and len(fields) > 1:
            softnet_lines.append(" ".join(fields[1:]))
            continue
        if kind not in ("interface", "rps", "xps") or len(fields) != 4:
            raise ValueError(f"unrecognized router probe line: {line}")
        _, interface, name, value = fields
        if interface not in snapshot["interfaces"]:
            raise ValueError(f"unexpected interface in probe: {interface}")
        target = "interfaces" if kind == "interface" else kind
        if kind == "interface":
            if name not in INTERFACE_COUNTERS:
                raise ValueError(f"unexpected interface counter: {name}")
            try:
                value = int(value)
            except ValueError as exc:
                raise ValueError(f"invalid interface counter: {interface} {name}") from exc
        snapshot[target][interface][name] = value
    snapshot["softnet"] = parse_softnet("\n".join(softnet_lines))
    for interface in interfaces:
        missing = [
            counter for counter in INTERFACE_COUNTERS
            if counter not in snapshot["interfaces"][interface]
        ]
        if missing:
            raise ValueError(f"missing {interface} counters: {', '.join(missing)}")
        for steering in ("rps", "xps"):
            if not snapshot[steering][interface]:
                raise ValueError(f"missing {interface} {steering.upper()} queues")
    return snapshot


def counter_delta(before, after, key, label=None):
    label = label or key
    if key not in before or key not in after:
        raise ValueError(f"missing counter for delta: {label}")
    delta = after[key] - before[key]
    if delta < 0:
        raise ValueError(f"counter decreased during round: {label}")
    return delta


def softnet_deltas(before, after):
    if len(before) != len(after):
        raise ValueError("softnet CPU count changed during round")
    result = []
    for old, new in zip(before, after):
        if old.get("cpu") != new.get("cpu"):
            raise ValueError("softnet CPU order changed during round")
        row = {"cpu": old["cpu"]}
        for counter in SOFTNET_COUNTERS:
            label = f"cpu{old['cpu']}.{counter}"
            row[f"{counter}_delta"] = counter_delta(old, new, counter, label)
        result.append(row)
    return result


def interface_deltas(before, after):
    if before.keys() != after.keys():
        raise ValueError("interface set changed during round")
    result = {}
    for interface, old in before.items():
        new = after[interface]
        for counter in INTERFACE_COUNTERS:
            label = f"net.{interface}.{counter}"
            result[f"{label}_delta"] = counter_delta(old, new, counter, label)
    return result


def nested_field(data, *path):
    value = data
    for name in path:
        if not isinstance(value, dict) or name not in value:
            raise ValueError(f"missing iperf3 field: {'.'.join(path)}")
        value = value[name]
    return value


def mbps(data, *path):
    value = nested_field(data, *path)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"invalid iperf3 rate: {'.'.join(path)}")
    return round(value / 1_000_000, 3)


def parse_iperf(text, direction, streams):
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("iperf3 did not return valid JSON") from exc
    connected = nested_field(data, "start", "connected")
    if not isinstance(connected, list):
        raise ValueError("invalid iperf3 field: start.connected")
    expected = streams * (2 if direction == "bidirectional" else 1)
    if len(connected) != expected:
        raise ValueError(f"expected {expected} iperf3 connections, got {len(connected)}")
    ports = []
    remote_ports = set()
    for connection in connected:
        if not isinstance(connection, dict):
            raise ValueError("invalid iperf3 connection")
        for key in ("local_port", "remote_port"):
            if isinstance(connection.get(key), bool) or not isinstance(connection.get(key), int):
                raise ValueError(f"missing iperf3 connection field: {key}")
        ports.append(connection["local_port"])
        remote_ports.add(connection["remote_port"])
    if len(remote_ports) != 1:
        raise ValueError("iperf3 connections use inconsistent server ports")
    result = {
        "client_ports": ports,
        "server_port": remote_ports.pop(),
        "upload_mbps": None,
        "download_mbps": None,
        "upload_retransmits": None,
    }
    if direction in ("upload", "bidirectional"):
        result["upload_mbps"] = mbps(data, "end", "sum_sent", "bits_per_second")
        retransmits = nested_field(data, "end", "sum_sent", "retransmits")
        if isinstance(retransmits, bool) or not isinstance(retransmits, int):
            raise ValueError("invalid iperf3 field: end.sum_sent.retransmits")
        result["upload_retransmits"] = retransmits
    if direction == "download":
        result["download_mbps"] = mbps(data, "end", "sum_received", "bits_per_second")
    elif direction == "bidirectional":
        result["download_mbps"] = mbps(
            data, "end", "sum_sent_bidir_reverse", "bits_per_second"
        )
    return result


def cleanup_process(process):
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def run_iperf(args):
    command = [
        args.iperf3, "-c", args.server, "-p", str(args.port),
        "-P", str(args.streams), "-t", str(args.duration), "--json",
    ]
    if args.direction == "download":
        command.append("--reverse")
    elif args.direction == "bidirectional":
        command.append("--bidir")
    process = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
    )
    try:
        stdout, stderr = process.communicate(timeout=args.duration + 30)
        if process.returncode:
            raise RuntimeError(f"iperf3 exited {process.returncode}: {stderr.strip()}")
        return parse_iperf(stdout, args.direction, args.streams)
    except BaseException:
        cleanup_process(process)
        raise


def probe_router(ssh, interfaces):
    try:
        result = subprocess.run(
            ssh + [probe_script(interfaces)], text=True, capture_output=True,
            encoding="utf-8", errors="replace", timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DeviceUnreachable(f"router probe failed: {exc}") from exc
    if result.returncode:
        raise DeviceUnreachable(
            f"router probe exited {result.returncode}: {result.stderr.strip()}"
        )
    return parse_probe(result.stdout, interfaces)


def run_round(args, ssh, number):
    record = {
        "round": number,
        "direction": args.direction,
        "streams": args.streams,
        "started_at": utc_now(),
        "status": "running",
    }
    started = time.monotonic()
    try:
        before = probe_router(ssh, args.interfaces)
        record.update(run_iperf(args))
        after = probe_router(ssh, args.interfaces)
        record.update({
            "softnet": softnet_deltas(before["softnet"], after["softnet"]),
            "softnet_before": before["softnet"],
            "softnet_after": after["softnet"],
            "interface_deltas": interface_deltas(
                before["interfaces"], after["interfaces"]
            ),
            "interface_before": before["interfaces"],
            "interface_after": after["interfaces"],
            "rps_xps_preserved": all(
                before[key] == after[key] for key in ("rps", "xps")
            ),
            "status": "completed",
        })
        return record
    except Exception as exc:
        record["status"] = "failed"
        record["error"] = str(exc)
        raise
    finally:
        record["finished_at"] = utc_now()
        record["monitor_seconds"] = round(time.monotonic() - started, 3)


def median(records, key):
    values = [record[key] for record in records if record.get(key) is not None]
    return round(statistics.median(values), 3) if values else None


def summarize(report):
    rounds = report["rounds"]
    report["upload_median_mbps"] = median(rounds, "upload_mbps")
    report["download_median_mbps"] = median(rounds, "download_mbps")
    report["softnet_drop_delta_total"] = sum(
        row["dropped_delta"] for record in rounds for row in record["softnet"]
    )
    report["time_squeeze_delta_total"] = sum(
        row["time_squeeze_delta"] for record in rounds for row in record["softnet"]
    )
    report["interface_error_delta_total"] = sum(
        value for record in rounds for key, value in record["interface_deltas"].items()
        if key.endswith(("rx_errors_delta", "tx_errors_delta"))
    )
    report["reproduced_softnet_drops"] = report["softnet_drop_delta_total"] > 0


def write_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as output:
        json.dump(report, output, indent=2, sort_keys=True)
        output.write("\n")


def arguments():
    parser = argparse.ArgumentParser(
        description="Controlled multi-stream ARS2 diagnostics with read-only RPS/XPS probes"
    )
    parser.add_argument("--host", default="192.168.100.1", help="ARS2 SSH address")
    parser.add_argument("--server", required=True, help="existing iperf3 server address")
    parser.add_argument("--key", required=True, help="SSH private key path")
    parser.add_argument("--output", default="ars2-network-reliability.json")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--streams", type=int, default=4)
    parser.add_argument("--duration", type=int, default=20, help="seconds per round")
    parser.add_argument(
        "--direction", choices=("upload", "download", "bidirectional"),
        default="bidirectional",
    )
    parser.add_argument("--port", type=int, default=5201, help="iperf3 server port")
    parser.add_argument("--interfaces", default="eth0,eth1")
    parser.add_argument("--iperf3", default="iperf3", help="local iperf3 executable")
    parser.add_argument("--topology", help="additional topology description")
    return parser.parse_args()


def main():
    args = arguments()
    if args.rounds <= 0 or args.streams <= 0 or args.duration <= 0:
        raise SystemExit("rounds, streams and duration must be positive")
    if not 1 <= args.port <= 65535:
        raise SystemExit("port must be between 1 and 65535")
    args.interfaces = [name.strip() for name in args.interfaces.split(",") if name.strip()]
    if not args.interfaces:
        raise SystemExit("at least one interface is required")
    probe_script(args.interfaces)
    output = Path(args.output).expanduser()
    topology = args.topology or (
        f"ARS2 {args.host}; local iperf3 client to {args.server}:{args.port}; "
        f"{args.direction}, {args.streams} streams"
    )
    report = {
        "schema": 1,
        "tool": "ars2-network-reliability",
        "status": "running",
        "started_at": utc_now(),
        "topology": topology,
        "parameters": {
            "rounds": args.rounds,
            "streams": args.streams,
            "direction": args.direction,
            "duration_seconds": args.duration,
            "server": args.server,
            "server_port": args.port,
            "interfaces": args.interfaces,
        },
        "configuration": {"changes": "not_determined"},
        "rps_xps_preserved": None,
        "rounds": [],
    }
    try:
        with tempfile.TemporaryDirectory(prefix="ars2-network-reliability-") as directory:
            ssh = [
                "ssh", "-o", "LogLevel=ERROR", "-o", "StrictHostKeyChecking=no",
                "-o", f"UserKnownHostsFile={Path(directory) / 'known_hosts'}",
                "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
                "-i", str(Path(args.key).expanduser()), f"root@{args.host}",
            ]
            initial = probe_router(ssh, args.interfaces)
            report["configuration"].update({
                "rps": initial["rps"], "xps": initial["xps"], "changes": "none",
            })
            report["rps_xps_preserved"] = True
            for number in range(1, args.rounds + 1):
                record = run_round(args, ssh, number)
                report["rounds"].append(record)
                report["rps_xps_preserved"] = (
                    report["rps_xps_preserved"] and record["rps_xps_preserved"]
                )
            if not report["rps_xps_preserved"]:
                report["configuration"]["changes"] = "changed during run"
                raise RuntimeError("RPS/XPS changed during the diagnostic run")
        summarize(report)
        report["status"] = "completed"
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        report["finished_at"] = utc_now()
        write_report(output, report)
        print(f"FAIL: {exc}")
        return 1
    report["finished_at"] = utc_now()
    write_report(output, report)
    print(f"PASS: wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
