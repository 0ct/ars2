import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts-windows/ars2_rx_drop_diag.py"
SPEC = importlib.util.spec_from_file_location("ars2_rx_drop_diag", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


FORMAT = """name: kfree_skb
format:
	field:void * skbaddr;
	field:void * location;
	field:void * rx_sk;
	field:unsigned short protocol;
	field:enum skb_drop_reason reason;
"""
SOFTNET = "00000064 00000001 00000002 00000000 00000000 00000000 00000000 00000003 00000004"
TRACE_EVENTS = (
    "trace host-123 [000] .... 1.0: skb:kfree_skb: skbaddr=0x1 rx_sk=0x0 "
    "protocol=65530 location=__netif_receive_skb_core+0x1/0x2 reason: UNHANDLED_PROTO\n"
)


def asic_block(rcv=1000, drop=7, unicast=10, snd=2000):
    return f"""<Port: 4>
Rx counters
	 Rcv {rcv} bytes, TpPortInDiscard 2, DropEvent {drop}
	 CRCAlignErr 3, SymbolErr 4, FragErr 5, JabberErr 6
	 Unicast {unicast} pkts, Multicast 11 pkts, Broadcast 12 pkts
	 < 64: 13 pkts, 64: 14 pkts, 65 -127: 15 pkts, 128 -255: 16 pkts
	 256 - 511: 17 pkts, 512 - 1023: 18 pkts, 1024 - 1518: 19 pkts
	 oversize: 20 pkts, Control unknown 21 pkts, Pause 22 pkts
Output counters
	 Snd {snd} bytes, Unicast 23 pkts, Multicast 24 pkts
	 Broadcast 25 pkts, Late collision 26, Deferred transmission 27
	 Collisions 28, Single collision 29, Multiple collision 30, pause 31
"""


def asic_text(rcv=1000, drop=7, unicast=10, snd=2000):
    return "<Port: 3>\nRx counters\n" + asic_block(rcv, drop, unicast, snd) + "<Whole system counters>\n\t CpuEvent 1 pkts\n"


def snapshot(rx_dropped=100, rcv=1000, drop=7, unicast=10, softnet=SOFTNET):
    return (
        f"rx_dropped {rx_dropped}\nsoftnet {softnet}\n"
        f"asic_begin\n{asic_text(rcv, drop, unicast)}asic_end\n"
    )


def capture_text(events=None, enable=0, after_rx=105):
    if events is None:
        events = (
            TRACE_EVENTS.replace("host-123", "host-124").replace("1.0:", "1.1:")
            + TRACE_EVENTS.replace("host-123", "host-125").replace("1.0:", "1.2:")
            + TRACE_EVENTS.replace("protocol=65530", "protocol=35130").replace("host-123", "host-126")
            + TRACE_EVENTS.replace("protocol=65530", "protocol=35130").replace("host-123", "host-127")
            + "trace host-128 [000] .... 1.4: skb:kfree_skb: skbaddr=0x2 rx_sk=0x0 "
              "protocol=2048 location=ip_rcv+0x1/0x2 reason: NOT_SPECIFIED\n"
        )
    return (
        f"trace_path /sys/kernel/tracing\nenable_before {enable}\n"
        f"before_begin\n{snapshot()}before_end\n"
        f"events_begin\n{events}events_end\n"
        f"after_begin\n{snapshot(rx_dropped=after_rx, rcv=1100, drop=12, unicast=15, softnet=SOFTNET.replace('00000001', '00000006', 1))}after_end\n"
    )


def inspection_text(enable=0):
    return f"trace_path /sys/kernel/tracing\nenable_before {enable}\nformat_begin\n{FORMAT}format_end\n"


class RxDropDiagTest(unittest.TestCase):
    def test_asic_parser_uses_port4_rx_and_output_fields(self):
        result = MODULE.parse_asic(asic_text())
        self.assertEqual(result["port"], 4)
        self.assertEqual(result["rx"]["rcv_bytes"], 1000)
        self.assertEqual(result["rx"]["tp_port_in_discard"], 2)
        self.assertEqual(result["rx"]["drop_event"], 7)
        self.assertEqual(result["rx"]["packets_1024_1518"], 19)
        self.assertEqual(result["tx"]["snd_bytes"], 2000)
        self.assertEqual(result["tx"]["pause_packets"], 31)
        self.assertNotIn("qm_discard", result["rx"])

    def test_asic_parser_accepts_optional_qm_discard(self):
        text = asic_text().replace("DropEvent 7", "DropEvent 7, QmDiscard  8")
        self.assertEqual(MODULE.parse_asic(text)["rx"]["qm_discard"], 8)

    def test_missing_asic_field_and_port_fail(self):
        with self.assertRaisesRegex(ValueError, "rx.crc_align_err"):
            MODULE.parse_asic(asic_text().replace(
                "\t CRCAlignErr 3, SymbolErr 4, FragErr 5, JabberErr 6\n", ""
            ))
        with self.assertRaisesRegex(ValueError, "Port 4"):
            MODULE.parse_asic(asic_text().replace("<Port: 4>", "<Port: 2>"))

    def test_event_classification_maps_candidates_and_sorts_output(self):
        result = MODULE.parse_capture(capture_text(), "/sys/kernel/tracing")
        events = result["events"]
        self.assertEqual(events["total"], 5)
        self.assertEqual(events["unhandled_proto"], 4)
        self.assertEqual(events["unhandled_proto_protocols"], [
            {"protocol": 35130, "protocol_hex": "0x893a", "protocol_name": "IEEE1905.1", "count": 2},
            {"protocol": 65530, "protocol_hex": "0xfffa", "protocol_name": "UNKNOWN", "count": 2},
        ])
        self.assertEqual(events["categories"][0]["location"], "ip_rcv+0x1/0x2")
        self.assertEqual(events["categories"][0]["reason"], "NOT_SPECIFIED")
        self.assertEqual(
            json.dumps(events, sort_keys=True),
            json.dumps(MODULE.parse_capture(capture_text(), "/sys/kernel/tracing")["events"], sort_keys=True),
        )

    def test_event_missing_reason_fails(self):
        events = TRACE_EVENTS.replace(" reason: UNHANDLED_PROTO", "")
        with self.assertRaisesRegex(ValueError, "missing protocol, reason, or location"):
            MODULE.parse_capture(capture_text(events=events), "/sys/kernel/tracing")

    def test_trace_format_missing_field_fails(self):
        with self.assertRaisesRegex(ValueError, "protocol"):
            MODULE.parse_inspection(inspection_text().replace(
                "\tfield:unsigned short protocol;\n", ""
            ))

    def test_snapshot_deltas_cover_eth0_softnet_and_asic(self):
        result = MODULE.parse_capture(capture_text(), "/sys/kernel/tracing")
        self.assertEqual(result["deltas"]["eth0_rx_dropped"], 5)
        self.assertEqual(result["deltas"]["softnet"][0]["dropped"], 5)
        self.assertEqual(result["deltas"]["asic_port4"]["rx"]["drop_event"], 5)
        self.assertEqual(result["deltas"]["asic_port4"]["rx"]["unicast_packets"], 5)
        self.assertFalse(result["quantity_match"]["matches"])

    def test_quantity_match_requires_equal_counts_and_tracks_positive_delta(self):
        events = TRACE_EVENTS * 5
        result = MODULE.parse_capture(capture_text(events=events), "/sys/kernel/tracing")
        self.assertTrue(result["quantity_match"]["matches"])
        self.assertTrue(result["quantity_match"]["positive_delta_match"])
        zero = MODULE.parse_capture(
            capture_text(events="", after_rx=100), "/sys/kernel/tracing"
        )
        self.assertTrue(zero["quantity_match"]["matches"])
        self.assertFalse(zero["quantity_match"]["positive_delta_match"])

    def test_counter_decrease_fails(self):
        with self.assertRaisesRegex(ValueError, "eth0.rx_dropped"):
            MODULE.parse_capture(capture_text(after_rx=99), "/sys/kernel/tracing")

    def test_capture_script_has_no_trace_reset_or_network_configuration(self):
        script = MODULE.capture_script("/sys/kernel/tracing", 10)
        self.assertIn("trace_pipe", script)
        self.assertIn("trap cleanup EXIT", script)
        self.assertIn("printf '0\\n' > \"$enable\"", script)
        for forbidden in (
            "current_tracer", "buffer_size_kb", "tcpdump", "iperf", "sysctl",
            "uci ", "rps_cpus", "xps_cpus", "netdev_max_backlog", "> \"$trace/trace\"",
        ):
            self.assertNotIn(forbidden, script)

    def test_timeout_failure_restores_original_enable_state(self):
        with mock.patch.object(MODULE, "run_remote", side_effect=[
            inspection_text(), MODULE.DiagnosticError("SSH command failed: timed out"), "0\n",
        ]) as remote:
            report = MODULE.capture_window(["ssh"], 5)
        self.assertEqual(report["status"], "failed")
        self.assertIn("timed out", report["error"])
        self.assertTrue(report["trace"]["restored"])
        self.assertEqual(report["trace"]["enable_after"], 0)
        self.assertIn("printf '0\\n'", remote.call_args_list[2].args[1])

    def test_capture_failure_restores_and_saves_no_pass_result(self):
        partial = "trace_path /sys/kernel/tracing\nenable_before 0\n"
        with mock.patch.object(MODULE, "run_remote", side_effect=[
            inspection_text(), MODULE.DiagnosticError("asicCounter read failed", partial), "0\n",
        ]):
            report = MODULE.capture_window(["ssh"], 5)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["c3_status"], "INCONCLUSIVE")
        self.assertNotIn("quantity_match", report)
        self.assertTrue(report["trace"]["restored"])

    def test_pre_enabled_tracepoint_is_preserved_without_enable_write(self):
        with mock.patch.object(MODULE, "run_remote", side_effect=[
            inspection_text(enable=1), capture_text(enable=1), "1\n",
        ]) as remote:
            report = MODULE.capture_window(["ssh"], 5)
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["trace"]["enable_before"], 1)
        self.assertEqual(report["trace"]["enable_after"], 1)
        self.assertTrue(report["trace"]["restored"])
        self.assertNotIn(">", remote.call_args_list[2].args[1])

    def test_restore_failure_turns_collection_into_failure(self):
        with mock.patch.object(MODULE, "run_remote", side_effect=[
            inspection_text(), capture_text(), MODULE.DiagnosticError("restore unreachable"),
        ]):
            report = MODULE.capture_window(["ssh"], 5)
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["trace"]["restored"])
        self.assertIn("restore failed", report["error"])

    def test_missing_tracepoint_fails_without_claiming_success(self):
        with mock.patch.object(
            MODULE, "run_remote",
            side_effect=MODULE.DiagnosticError("skb:kfree_skb tracepoint is unavailable"),
        ) as remote:
            report = MODULE.capture_window(["ssh"], 5)
        self.assertEqual(report["status"], "failed")
        self.assertIsNone(report["trace"]["restored"])
        self.assertEqual(remote.call_count, 1)

    def test_main_writes_failed_json_when_asic_counter_is_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "failed.json"
            argv = [str(SCRIPT), "--key", "unused", "--output", str(output), "--duration", "1"]
            with mock.patch("sys.argv", argv), mock.patch.object(
                MODULE, "run_remote",
                side_effect=MODULE.DiagnosticError("/proc/rtl865x/asicCounter is unavailable"),
            ):
                status = MODULE.main()
            report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(status, 1)
        self.assertEqual(report["status"], "failed")
        self.assertIn("asicCounter", report["error"])
        self.assertEqual(report["c3_status"], "INCONCLUSIVE")
        self.assertNotIn("quantity_match", report)

    def test_main_writes_complete_deterministic_json(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "result.json"
            argv = [str(SCRIPT), "--key", "unused", "--output", str(output), "--duration", "1"]
            with mock.patch("sys.argv", argv), mock.patch.object(
                MODULE, "run_remote", side_effect=[inspection_text(), capture_text(), "0\n"]
            ):
                status = MODULE.main()
            raw = output.read_text(encoding="utf-8")
            report = json.loads(raw)
        self.assertEqual(status, 0)
        self.assertEqual(raw, json.dumps(report, indent=2, sort_keys=True) + "\n")
        self.assertEqual(report["schema"], 1)
        self.assertEqual(report["parameters"]["asic_port"], 4)
        self.assertEqual(report["events"]["unhandled_proto"], 4)
        self.assertTrue(report["trace"]["restored"])
        self.assertEqual(report["c3_status"], "INCONCLUSIVE")

    def test_ssh_timeout_preserves_partial_output_for_cleanup(self):
        timeout = subprocess.TimeoutExpired("ssh", 10, output="enable_before 0\n")
        with mock.patch.object(MODULE.subprocess, "run", side_effect=timeout):
            with self.assertRaises(MODULE.DiagnosticError) as raised:
                MODULE.run_remote(["ssh"], "script", 10)
        self.assertEqual(raised.exception.output, "enable_before 0\n")


if __name__ == "__main__":
    unittest.main()
