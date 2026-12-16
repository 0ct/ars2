use std::{fs, process::Command};

use ars2_cli::model::SampleRecord;
use assert_cmd::{assert::OutputAssertExt, cargo::CommandCargoExt};
use predicates::prelude::*;
use serde_json::Value;
use tempfile::tempdir;

fn ars2() -> Command {
    Command::cargo_bin("ars2").unwrap()
}

fn one_shot_record() -> SampleRecord {
    let mut record = SampleRecord::new(1, 100.0);
    record.reachable = true;
    record.mode = Some("once".to_string());
    record.requested_duration_seconds = Some(0.0);
    record.requested_interval_seconds = Some(5.0);
    for (name, value) in [
        ("boot_id", "abc"),
        ("scpu_hz", "800000000"),
        ("cpudvs_uv", "875000"),
        ("cpufreq_governor", "userspace"),
        ("sata_crc", "0"),
        ("critical_dmesg_count", "0"),
        ("jellyfin_health", "healthy"),
        ("eth0_rx_errors", "0"),
        ("eth0_tx_errors", "0"),
        ("eth0_rx_dropped", "0"),
        ("eth0_tx_dropped", "0"),
        ("eth1_rx_errors", "0"),
        ("eth1_tx_errors", "0"),
        ("eth1_rx_dropped", "0"),
        ("eth1_tx_dropped", "0"),
    ] {
        record
            .fields
            .insert(name.to_string(), Value::String(value.to_string()));
    }
    record
}

#[test]
fn help_lists_all_commands() {
    ars2().arg("--help").assert().success().stdout(
        predicate::str::contains("doctor")
            .and(predicate::str::contains("monitor"))
            .and(predicate::str::contains("report"))
            .and(predicate::str::contains("trends"))
            .and(predicate::str::contains("verify-release")),
    );
}

#[test]
fn report_writes_json_and_returns_success_for_valid_one_shot() {
    let directory = tempdir().unwrap();
    let input = directory.path().join("samples.jsonl");
    let output = directory.path().join("report.json");
    fs::write(
        &input,
        serde_json::to_string(&one_shot_record()).unwrap() + "\n",
    )
    .unwrap();
    ars2()
        .args([
            "report",
            input.to_str().unwrap(),
            "--format",
            "json",
            "--output",
        ])
        .arg(&output)
        .assert()
        .success()
        .stdout(predicate::str::contains("\"status\": \"PASS\""));
    let report: Value = serde_json::from_slice(&fs::read(output).unwrap()).unwrap();
    assert_eq!(report["status"], "PASS");
}

#[test]
fn report_uses_distinct_exit_codes_for_incomplete_and_invalid_logs() {
    let directory = tempdir().unwrap();
    let empty = directory.path().join("empty.jsonl");
    fs::write(&empty, "").unwrap();
    ars2()
        .args(["report", empty.to_str().unwrap()])
        .assert()
        .code(3)
        .stdout(predicate::str::contains("Status: INCOMPLETE"));

    let malformed = directory.path().join("malformed.jsonl");
    fs::write(&malformed, "{bad}\n").unwrap();
    ars2()
        .args(["report", malformed.to_str().unwrap()])
        .assert()
        .code(2)
        .stderr(predicate::str::contains("invalid JSONL"));
}

#[test]
fn verify_release_returns_failure_for_missing_assets() {
    let directory = tempdir().unwrap();
    ars2()
        .args(["verify-release", directory.path().to_str().unwrap()])
        .assert()
        .code(1)
        .stdout(
            predicate::str::contains("Status: FAIL")
                .and(predicate::str::contains("manifest.json"))
                .and(predicate::str::contains("SHA256SUMS")),
        );
}

#[test]
fn device_commands_reject_missing_key_before_connecting() {
    let directory = tempdir().unwrap();
    let missing = directory.path().join("missing-key");
    for command in ["doctor", "monitor"] {
        ars2()
            .arg(command)
            .arg("--key")
            .arg(&missing)
            .assert()
            .code(2)
            .stderr(predicate::str::contains("SSH private key does not exist"));
    }
}
