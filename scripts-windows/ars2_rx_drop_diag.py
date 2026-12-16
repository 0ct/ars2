#!/usr/bin/env python3
import argparse
import json
import re
import subprocess
import tempfile
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


TRACING_ROOTS = ("/sys/kernel/tracing", "/sys/kernel/debug/tracing")
TRACE_FIELDS = ("location", "protocol", "reason")
SOFTNET_COLUMNS = {"dropped": 1, "time_squeeze": 2, "received_rps": 7, "flow_limit": 8}
PROTOCOL_NAMES = {
    0x0800: "IPv4",
    0x0806: "ARP",
    0x86DD: "IPv6",
    0x88CC: "LLDP",
    0x893A: "IEEE1905.1",
}
ASIC_PATTERNS = (
    ("rx", ("rcv_bytes", "tp_port_in_discard", "drop_event", "qm_discard"), re.compile(
        r"Rcv (\d+) bytes, TpPortInDiscard (\d+), DropEvent (\d+)(?:, QmDiscard\s+(\d+))?"
    )),
    ("rx", ("crc_align_err", "symbol_err", "frag_err", "jabber_err"), re.compile(
        r"CRCAlignErr (\d+), SymbolErr (\d+), FragErr (\d+), JabberErr (\d+)"
    )),
    ("rx", ("unicast_packets", "multicast_packets", "broadcast_packets"), re.compile(
        r"Unicast (\d+) pkts, Multicast (\d+) pkts, Broadcast (\d+) pkts"
    )),
    ("rx", ("undersize_packets", "packets_64", "packets_65_127", "packets_128_255"), re.compile(
        r"< 64: (\d+) pkts, 64: (\d+) pkts, 65 -127: (\d+) pkts, 128 -255: (\d+) pkts"
    )),
    ("rx", ("packets_256_511", "packets_512_1023", "packets_1024_1518"), re.compile(
        r"256 - 511: (\d+) pkts, 512 - 1023: (\d+) pkts, 1024 - 1518: (\d+) pkts"
    )),
    ("rx", ("oversize_packets", "control_unknown_packets", "pause_packets"), re.compile(
        r"oversize: (\d+) pkts, Control unknown (\d+) pkts, Pause (\d+) pkts"
    )),
    ("tx", ("snd_bytes", "unicast_packets", "multicast_packets"), re.compile(
        r"Snd (\d+) bytes, Unicast (\d+) pkts, Multicast (\d+) pkts"
    )),
    ("tx", ("broadcast_packets", "late_collision", "deferred_transmission"), re.compile(
        r"Broadcast (\d+) pkts, Late collision (\d+), Deferred transmission (\d+)"
    )),
    ("tx", ("collisions", "single_collision", "multiple_collision", "pause_packets"), re.compile(
        r"Collisions (\d+), Single collision (\d+), Multiple collision (\d+), pause (\d+)"
    )),
)


class DiagnosticError(RuntimeError):
    def __init__(self, message, output=""):
        super().__init__(message)
        self.output = output


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def inspect_script():
    return '''trace=
for candidate in /sys/kernel/tracing /sys/kernel/debug/tracing; do
 if [ -r "$candidate/events/skb/kfree_skb/format" ] && [ -r "$candidate/events/skb/kfree_skb/enable" ] && [ -r "$candidate/trace_pipe" ]; then
  trace=$candidate
  break
 fi
done
if [ -z "$trace" ]; then
 echo 'skb:kfree_skb tracepoint or trace_pipe is unavailable' >&2
 exit 1
fi
printf 'trace_path %s\n' "$trace"
printf 'enable_before '
cat "$trace/events/skb/kfree_skb/enable" || exit 1
printf 'format_begin\n'
cat "$trace/events/skb/kfree_skb/format" || exit 1
printf 'format_end\n' '''


def capture_script(trace, duration):
    if trace not in TRACING_ROOTS:
        raise ValueError("unexpected tracing root")
    return f'''trace={trace}
event=$trace/events/skb/kfree_skb
enable=$event/enable
reader=
enabled=0
cleanup() {{
 status=$?
 trap - EXIT HUP INT TERM
 if [ -n "$reader" ]; then
  kill "$reader" 2>/dev/null
  wait "$reader" 2>/dev/null
 fi
 if [ "$enabled" = 1 ]; then
  if ! printf '0\\n' > "$enable"; then
   echo 'failed to restore kfree_skb enable=0' >&2
   status=1
  fi
 fi
 exit "$status"
}}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM
emit_snapshot() {{
 printf 'rx_dropped '
 cat /sys/class/net/eth0/statistics/rx_dropped || return 1
 awk '{{print "softnet " $0}}' /proc/net/softnet_stat || return 1
 printf 'asic_begin\\n'
 cat /proc/rtl865x/asicCounter || return 1
 printf 'asic_end\\n'
}}
if [ ! -r /proc/rtl865x/asicCounter ]; then
 echo '/proc/rtl865x/asicCounter is unavailable' >&2
 exit 1
fi
if [ ! -r "$event/format" ] || [ ! -r "$enable" ] || [ ! -r "$trace/trace_pipe" ]; then
 echo 'skb:kfree_skb tracepoint or trace_pipe is unavailable' >&2
 exit 1
fi
original=$(cat "$enable") || exit 1
case "$original" in
 0) [ -w "$enable" ] || {{ echo 'kfree_skb enable is not writable' >&2; exit 1; }} ;;
 1) ;;
 *) echo 'invalid kfree_skb enable state' >&2; exit 1 ;;
esac
printf 'trace_path %s\\n' "$trace"
printf 'enable_before %s\\n' "$original"
printf 'before_begin\\n'
emit_snapshot || exit 1
printf 'before_end\\n'
exec 3< "$trace/trace_pipe" || exit 1
printf 'events_begin\\n'
while IFS= read -r line; do
 printf 'trace %s\\n' "$line"
done <&3 &
reader=$!
exec 3<&-
if [ "$original" = 0 ]; then
 enabled=1
 printf '1\\n' > "$enable" || exit 1
fi
sleep {duration} || exit 1
kill "$reader" || exit 1
wait "$reader" 2>/dev/null
reader=
printf 'events_end\\n'
printf 'after_begin\\n'
emit_snapshot || exit 1
printf 'after_end\\n' '''


def restore_script(trace, original):
    if trace not in TRACING_ROOTS or original not in (0, 1):
        raise ValueError("invalid trace cleanup state")
    write = f"printf '0\\n' > {trace}/events/skb/kfree_skb/enable || exit 1\n" if original == 0 else ""
    return write + f"cat {trace}/events/skb/kfree_skb/enable"


def run_remote(ssh, script, timeout):
    try:
        result = subprocess.run(
            ssh + [script], text=True, capture_output=True,
            encoding="utf-8", errors="replace", timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        output = getattr(exc, "stdout", "") or ""
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="replace")
        raise DiagnosticError(f"SSH command failed: {exc}", output) from exc
    if result.returncode:
        raise DiagnosticError(
            f"SSH command exited {result.returncode}: {result.stderr.strip()}",
            result.stdout,
        )
    return result.stdout


def section(text, name):
    lines = text.splitlines()
    begin = f"{name}_begin"
    end = f"{name}_end"
    if lines.count(begin) != 1 or lines.count(end) != 1:
        raise ValueError(f"missing or duplicate capture section: {name}")
    start = lines.index(begin) + 1
    stop = lines.index(end)
    if stop < start:
        raise ValueError(f"invalid capture section order: {name}")
    return "\n".join(lines[start:stop]) + "\n"


def validate_trace_format(text):
    for field in TRACE_FIELDS:
        if not re.search(rf"field:[^;]*\b{field};", text):
            raise ValueError(f"kfree_skb format is missing field: {field}")


def parse_inspection(text):
    match = re.search(r"^trace_path (\S+)$", text, re.MULTILINE)
    enable = re.search(r"^enable_before ([01])$", text, re.MULTILINE)
    if not match or match.group(1) not in TRACING_ROOTS or not enable:
        raise ValueError("missing or invalid trace inspection metadata")
    validate_trace_format(section(text, "format"))
    return match.group(1), int(enable.group(1))


def parse_softnet(text):
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        columns = line.split()
        if len(columns) <= max(SOFTNET_COLUMNS.values()):
            raise ValueError("softnet row has missing fields")
        try:
            values = {name: int(columns[index], 16) for name, index in SOFTNET_COLUMNS.items()}
        except ValueError as exc:
            raise ValueError("softnet row contains a non-hexadecimal counter") from exc
        rows.append({"cpu": len(rows), **values})
    if not rows:
        raise ValueError("missing softnet counters")
    return rows


def parse_asic(text, port=4):
    marker = f"<Port: {port}>"
    lines = text.splitlines()
    if lines.count(marker) != 1:
        raise ValueError(f"missing or duplicate asicCounter Port {port}")
    start = lines.index(marker) + 1
    stop = next((i for i in range(start, len(lines)) if lines[i].startswith("<")), len(lines))
    result = {"port": port, "rx": {}, "tx": {}}
    current = None
    found = set()
    for raw in lines[start:stop]:
        line = raw.strip()
        if not line:
            continue
        if line == "Rx counters":
            current = "rx"
            continue
        if line == "Output counters":
            current = "tx"
            continue
        for direction, names, pattern in ASIC_PATTERNS:
            match = pattern.fullmatch(line)
            if not match:
                continue
            if current != direction:
                raise ValueError(f"asicCounter line is outside {direction} counters: {line}")
            found.add((direction, names[0]))
            for name, value in zip(names, match.groups()):
                if value is not None:
                    result[direction][name] = int(value)
            break
        else:
            raise ValueError(f"unrecognized asicCounter Port {port} line: {line}")
    missing = [f"{direction}.{names[0]}" for direction, names, _ in ASIC_PATTERNS
               if (direction, names[0]) not in found]
    if missing:
        raise ValueError(f"asicCounter Port {port} has missing fields: {', '.join(missing)}")
    return result


def parse_snapshot(text):
    rx_values = []
    softnet_lines = []
    other = []
    for line in text.splitlines():
        if line.startswith("rx_dropped "):
            rx_values.append(line)
        elif line.startswith("softnet "):
            softnet_lines.append(line[len("softnet "):])
        else:
            other.append(line)
    if len(rx_values) != 1:
        raise ValueError("missing or duplicate eth0 rx_dropped")
    fields = rx_values[0].split()
    if len(fields) != 2:
        raise ValueError("invalid eth0 rx_dropped")
    try:
        rx_dropped = int(fields[1])
    except ValueError as exc:
        raise ValueError("invalid eth0 rx_dropped") from exc
    return {
        "eth0_rx_dropped": rx_dropped,
        "softnet": parse_softnet("\n".join(softnet_lines)),
        "asic_port4": parse_asic(section("\n".join(other), "asic")),
    }


def parse_events(text):
    counts = Counter()
    for line in text.splitlines():
        if not line.startswith("trace "):
            if line.strip():
                raise ValueError(f"unrecognized trace_pipe line: {line}")
            continue
        line = line[len("trace "):]
        if "skb:kfree_skb:" not in line:
            continue
        fields = line.split("skb:kfree_skb:", 1)[1]
        protocol = re.search(r"(?:^|\s)protocol=(\d+)(?:\s|$)", fields)
        location = re.search(r"(?:^|\s)location=(\S+)(?:\s|$)", fields)
        reason = re.search(r"(?:^|\s)reason:\s*(\S+)(?:\s|$)", fields)
        if not protocol or not location or not reason:
            raise ValueError("kfree_skb event has missing protocol, reason, or location")
        value = int(protocol.group(1))
        if not 0 <= value <= 0xFFFF:
            raise ValueError("kfree_skb protocol is outside unsigned short range")
        counts[(value, reason.group(1), location.group(1))] += 1
    categories = [
        {
            "protocol": protocol,
            "protocol_hex": f"0x{protocol:04x}",
            "protocol_name": PROTOCOL_NAMES.get(protocol, "UNKNOWN"),
            "reason": reason,
            "location": location,
            "count": count,
        }
        for (protocol, reason, location), count in sorted(counts.items())
    ]
    protocol_counts = Counter()
    for (protocol, reason, _), count in counts.items():
        if reason == "UNHANDLED_PROTO":
            protocol_counts[protocol] += count
    unhandled_protocols = [
        {
            "protocol": protocol,
            "protocol_hex": f"0x{protocol:04x}",
            "protocol_name": PROTOCOL_NAMES.get(protocol, "UNKNOWN"),
            "count": count,
        }
        for protocol, count in sorted(protocol_counts.items())
    ]
    return {
        "total": sum(counts.values()),
        "unhandled_proto": sum(protocol_counts.values()),
        "categories": categories,
        "unhandled_proto_protocols": unhandled_protocols,
    }


def counter_delta(before, after, label):
    if isinstance(before, dict):
        if before.keys() != after.keys():
            raise ValueError(f"counter fields changed during window: {label}")
        return {key: counter_delta(before[key], after[key], f"{label}.{key}") for key in before}
    delta = after - before
    if delta < 0:
        raise ValueError(f"counter decreased during window: {label}")
    return delta


def build_deltas(before, after):
    if len(before["softnet"]) != len(after["softnet"]):
        raise ValueError("softnet CPU count changed during window")
    softnet = []
    for old, new in zip(before["softnet"], after["softnet"]):
        if old["cpu"] != new["cpu"]:
            raise ValueError("softnet CPU order changed during window")
        softnet.append(counter_delta(old, new, f"softnet.cpu{old['cpu']}"))
    return {
        "eth0_rx_dropped": counter_delta(
            before["eth0_rx_dropped"], after["eth0_rx_dropped"], "eth0.rx_dropped"
        ),
        "softnet": softnet,
        "asic_port4": {
            direction: counter_delta(
                before["asic_port4"][direction], after["asic_port4"][direction],
                f"asic.port4.{direction}",
            )
            for direction in ("rx", "tx")
        },
    }


def parse_capture(text, expected_trace):
    trace_match = re.search(r"^trace_path (\S+)$", text, re.MULTILINE)
    enable_match = re.search(r"^enable_before ([01])$", text, re.MULTILINE)
    if not trace_match or trace_match.group(1) != expected_trace or not enable_match:
        raise ValueError("capture has missing or inconsistent trace metadata")
    before = parse_snapshot(section(text, "before"))
    after = parse_snapshot(section(text, "after"))
    events = parse_events(section(text, "events"))
    deltas = build_deltas(before, after)
    rx_delta = deltas["eth0_rx_dropped"]
    unhandled = events["unhandled_proto"]
    return {
        "trace": {"path": expected_trace, "enable_before": int(enable_match.group(1))},
        "before": before,
        "after": after,
        "events": events,
        "deltas": deltas,
        "quantity_match": {
            "rx_dropped_delta": rx_delta,
            "unhandled_proto_events": unhandled,
            "matches": rx_delta == unhandled,
            "positive_delta_match": rx_delta > 0 and rx_delta == unhandled,
        },
    }


def capture_window(ssh, duration):
    started = time.monotonic()
    report = {
        "status": "failed",
        "c3_status": "INCONCLUSIVE",
        "window": {"requested_seconds": duration, "started_at": utc_now()},
        "trace": {
            "path": None, "enable_before": None, "enable_after": None, "restored": None,
        },
    }
    output = ""
    trace = None
    original = None
    try:
        trace, original = parse_inspection(run_remote(ssh, inspect_script(), 20))
        output = run_remote(ssh, capture_script(trace, duration), duration + 20)
        report.update(parse_capture(output, trace))
        report["status"] = "completed"
    except Exception as exc:
        report["error"] = str(exc)
        output = getattr(exc, "output", output)
    finally:
        match = re.search(r"^enable_before ([01])$", output, re.MULTILINE)
        if match:
            original = int(match.group(1))
        if trace is not None and original is not None:
            try:
                after = int(run_remote(ssh, restore_script(trace, original), 20).strip())
                report["trace"]["enable_after"] = after
                report["trace"]["restored"] = after == original
                if after != original:
                    raise DiagnosticError(
                        f"kfree_skb enable restore mismatch: expected {original}, got {after}"
                    )
            except Exception as exc:
                report["status"] = "failed"
                report["trace"]["restored"] = False
                cleanup_error = f"kfree_skb enable restore failed: {exc}"
                report["error"] = "; ".join(filter(None, (report.get("error"), cleanup_error)))
        report["window"]["finished_at"] = utc_now()
        report["window"]["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return report


def write_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as output:
        json.dump(report, output, indent=2, sort_keys=True)
        output.write("\n")


def arguments():
    parser = argparse.ArgumentParser(
        description="Bounded read-only ARS2 eth0 rx_dropped and skb:kfree_skb diagnostic"
    )
    parser.add_argument("--host", default="192.168.100.1", help="ARS2 SSH address")
    parser.add_argument("--key", required=True, help="SSH private key path")
    parser.add_argument("--duration", type=int, default=30, help="capture window in seconds, max 300")
    parser.add_argument("--output", default="ars2-rx-drop-diag.json")
    return parser.parse_args()


def main():
    args = arguments()
    if not 1 <= args.duration <= 300:
        raise SystemExit("duration must be between 1 and 300 seconds")
    output = Path(args.output).expanduser()
    with tempfile.TemporaryDirectory(prefix="ars2-rx-drop-diag-") as directory:
        ssh = [
            "ssh", "-o", "LogLevel=ERROR", "-o", "StrictHostKeyChecking=no",
            "-o", f"UserKnownHostsFile={Path(directory) / 'known_hosts'}",
            "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
            "-i", str(Path(args.key).expanduser()), f"root@{args.host}",
        ]
        report = capture_window(ssh, args.duration)
    report.update({
        "schema": 1,
        "tool": "ars2-rx-drop-diag",
        "parameters": {"host": args.host, "interface": "eth0", "asic_port": 4},
        "limitations": [
            "kfree_skb is system-wide and has no network interface field",
            "quantity matching alone does not prove that UNHANDLED_PROTO caused eth0 rx_dropped",
            "no traffic is generated and tcpdump is not started",
        ],
    })
    write_report(output, report)
    if report["status"] == "completed":
        print(f"COMPLETED: wrote {output}; C3 remains INCONCLUSIVE")
        return 0
    print(f"FAIL: {report.get('error', 'unknown diagnostic error')}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
