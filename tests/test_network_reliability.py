import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts-windows/ars2_network_reliability.py"
SPEC = importlib.util.spec_from_file_location("ars2_network_reliability", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


SOFTNET_ROW = "00000064 00000001 00000002 00000000 00000000 00000000 00000000 00000003 00000004"


def probe_text():
    lines = [f"softnet {SOFTNET_ROW}"]
    for interface in ("eth0", "eth1"):
        for counter in MODULE.INTERFACE_COUNTERS:
            lines.append(f"interface {interface} {counter} 10")
        lines.extend((f"rps {interface} rx-0 0000000e", f"xps {interface} tx-0 00000000"))
    return "\n".join(lines) + "\n"


def snapshot(drop=1, rx_errors=10):
    data = MODULE.parse_probe(probe_text(), ["eth0", "eth1"])
    data["softnet"][0]["dropped"] = drop
    for interface in data["interfaces"].values():
        interface["rx_errors"] = rx_errors
    return data


def iperf_data(direction="bidirectional", streams=2):
    connections = streams * (2 if direction == "bidirectional" else 1)
    data = {
        "start": {
            "connected": [
                {"local_port": 40000 + index, "remote_port": 5201}
                for index in range(connections)
            ]
        },
        "end": {},
    }
    if direction in ("upload", "bidirectional"):
        data["end"]["sum_sent"] = {"bits_per_second": 437271000, "retransmits": 3}
    if direction == "download":
        data["end"]["sum_received"] = {"bits_per_second": 409434000}
    if direction == "bidirectional":
        data["end"]["sum_sent_bidir_reverse"] = {"bits_per_second": 409434000}
    return data


def iperf_result():
    return {
        "client_ports": [40000, 40001, 40002, 40003],
        "server_port": 5201,
        "upload_mbps": 437.271,
        "download_mbps": 409.434,
        "upload_retransmits": 3,
    }


class NetworkReliabilityTest(unittest.TestCase):
    def test_router_probe_is_read_only(self):
        script = MODULE.probe_script(["eth0", "eth1"])
        self.assertNotIn(">", script)
        for forbidden in ("uci ", "sysctl -w", "scaling_setspeed", "devmem", "reboot"):
            self.assertNotIn(forbidden, script)

    def test_parse_softnet_uses_per_cpu_hex_columns(self):
        rows = MODULE.parse_softnet(f"{SOFTNET_ROW}\n{SOFTNET_ROW}\n")
        self.assertEqual([row["cpu"] for row in rows], [0, 1])
        self.assertEqual(rows[0], {
            "cpu": 0, "dropped": 1, "time_squeeze": 2,
            "received_rps": 3, "flow_limit": 4,
        })

    def test_counter_deltas_cover_softnet_and_interfaces(self):
        before = snapshot()
        after = snapshot(drop=6, rx_errors=12)
        softnet = MODULE.softnet_deltas(before["softnet"], after["softnet"])
        interfaces = MODULE.interface_deltas(before["interfaces"], after["interfaces"])
        self.assertEqual(softnet[0]["dropped_delta"], 5)
        self.assertEqual(interfaces["net.eth0.rx_errors_delta"], 2)
        self.assertEqual(interfaces["net.eth1.tx_errors_delta"], 0)

    def test_missing_probe_field_fails(self):
        text = probe_text().replace("interface eth0 rx_errors 10\n", "")
        with self.assertRaisesRegex(ValueError, "missing eth0 counters: rx_errors"):
            MODULE.parse_probe(text, ["eth0", "eth1"])

    def test_missing_iperf_field_fails(self):
        data = iperf_data()
        del data["end"]["sum_sent_bidir_reverse"]
        with self.assertRaisesRegex(ValueError, "sum_sent_bidir_reverse"):
            MODULE.parse_iperf(json.dumps(data), "bidirectional", 2)

    def test_bidirectional_ports_and_rates_match_existing_record_shape(self):
        result = MODULE.parse_iperf(json.dumps(iperf_data()), "bidirectional", 2)
        self.assertEqual(result["client_ports"], [40000, 40001, 40002, 40003])
        self.assertEqual(result["server_port"], 5201)
        self.assertEqual(result["upload_mbps"], 437.271)
        self.assertEqual(result["download_mbps"], 409.434)
        self.assertEqual(result["upload_retransmits"], 3)

    def test_unreachable_router_is_reported(self):
        completed = subprocess.CompletedProcess(["ssh"], 255, stdout="", stderr="no route")
        with mock.patch.object(MODULE.subprocess, "run", return_value=completed):
            with self.assertRaisesRegex(MODULE.DeviceUnreachable, "no route"):
                MODULE.probe_router(["ssh"], ["eth0"])

    def test_timed_out_iperf_process_is_terminated(self):
        process = mock.Mock()
        process.poll.return_value = None
        process.communicate.side_effect = subprocess.TimeoutExpired("iperf3", 31)
        args = SimpleNamespace(
            iperf3="iperf3", server="192.0.2.1", port=5201, streams=4,
            duration=1, direction="bidirectional",
        )
        with mock.patch.object(MODULE.subprocess, "Popen", return_value=process):
            with self.assertRaises(subprocess.TimeoutExpired):
                MODULE.run_iperf(args)
        process.terminate.assert_called_once_with()
        process.wait.assert_called_once_with(timeout=5)
        process.kill.assert_not_called()

    def test_iperf_command_controls_streams_and_direction(self):
        process = mock.Mock()
        process.returncode = 0
        process.communicate.return_value = (json.dumps(iperf_data()), "")
        args = SimpleNamespace(
            iperf3="iperf3-custom", server="192.0.2.1", port=5201, streams=2,
            duration=20, direction="bidirectional",
        )
        with mock.patch.object(MODULE.subprocess, "Popen", return_value=process) as popen:
            result = MODULE.run_iperf(args)
        command = popen.call_args.args[0]
        self.assertEqual(command[command.index("-P") + 1], "2")
        self.assertIn("--bidir", command)
        self.assertEqual(result["client_ports"], [40000, 40001, 40002, 40003])

    def run_main(self, output, initial, before, after):
        argv = [
            str(SCRIPT), "--server", "192.0.2.1", "--key", "unused",
            "--output", str(output), "--rounds", "1", "--streams", "2",
            "--duration", "1", "--direction", "bidirectional",
        ]
        with mock.patch("sys.argv", argv), mock.patch.object(
            MODULE, "probe_router", side_effect=[initial, before, after]
        ), mock.patch.object(MODULE, "run_iperf", return_value=iperf_result()):
            status = MODULE.main()
        return status, json.loads(output.read_text(encoding="utf-8"))

    def test_successful_run_saves_complete_json(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "result.json"
            status, report = self.run_main(output, snapshot(), snapshot(), snapshot(drop=4))
        self.assertEqual(status, 0)
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["parameters"]["rounds"], 1)
        self.assertEqual(report["parameters"]["streams"], 2)
        self.assertEqual(report["rounds"][0]["client_ports"], [40000, 40001, 40002, 40003])
        self.assertEqual(report["rounds"][0]["softnet"][0]["dropped_delta"], 3)
        self.assertEqual(report["upload_median_mbps"], 437.271)
        self.assertEqual(report["download_median_mbps"], 409.434)
        self.assertTrue(report["rps_xps_preserved"])
        self.assertIn("started_at", report["rounds"][0])
        self.assertIn("finished_at", report["rounds"][0])

    def test_rps_xps_drift_fails_and_is_recorded(self):
        changed = snapshot()
        changed["rps"]["eth0"]["rx-0"] = "0000000f"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "drift.json"
            status, report = self.run_main(output, snapshot(), snapshot(), changed)
        self.assertEqual(status, 1)
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["rps_xps_preserved"])
        self.assertEqual(report["configuration"]["changes"], "changed during run")

    def test_unreachable_run_saves_failed_json(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "unreachable.json"
            argv = [
                str(SCRIPT), "--server", "192.0.2.1", "--key", "unused",
                "--output", str(output), "--rounds", "1", "--duration", "1",
            ]
            with mock.patch("sys.argv", argv), mock.patch.object(
                MODULE, "probe_router", side_effect=MODULE.DeviceUnreachable("no route")
            ):
                status = MODULE.main()
            report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(status, 1)
        self.assertEqual(report["status"], "failed")
        self.assertIn("no route", report["error"])
        self.assertEqual(report["configuration"]["changes"], "not_determined")


if __name__ == "__main__":
    unittest.main()
