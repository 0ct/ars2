use std::{collections::BTreeMap, fs, time::Duration};

use serde::Serialize;

use crate::{
    Outcome, Result,
    cli::{OutputFormat, ReportArgs},
    model::{Issue, SampleRecord},
    monitor::read_records,
};

const BASELINE_FIELDS: [&str; 3] = ["boot_id", "scpu_hz", "cpudvs_uv"];
const INTERFACE_ERROR_FIELDS: [&str; 4] = [
    "eth0_rx_errors",
    "eth0_tx_errors",
    "eth1_rx_errors",
    "eth1_tx_errors",
];
const INTERFACE_DROP_FIELDS: [&str; 4] = [
    "eth0_rx_dropped",
    "eth0_tx_dropped",
    "eth1_rx_dropped",
    "eth1_tx_dropped",
];
const DEFAULT_DURATION: f64 = 86400.0;
const DEFAULT_INTERVAL: f64 = 300.0;

#[derive(Debug, Serialize)]
pub struct AcceptanceReport {
    pub schema: u32,
    pub status: String,
    pub samples: usize,
    pub reachable_samples: usize,
    pub unreachable_samples: usize,
    pub first_local_time: Option<f64>,
    pub last_local_time: Option<f64>,
    pub observed_span_seconds: f64,
    pub requested_duration_seconds: f64,
    pub requested_interval_seconds: f64,
    pub maximum_gap_seconds: f64,
    pub baseline: BTreeMap<String, String>,
    pub issues: Vec<Issue>,
}

impl AcceptanceReport {
    pub fn outcome(&self) -> Outcome {
        match self.status.as_str() {
            "PASS" => Outcome::Pass,
            "INCOMPLETE" => Outcome::Incomplete,
            _ => Outcome::Fail,
        }
    }
}

fn incomplete(issues: &mut Vec<Issue>, code: &str, message: impl Into<String>) {
    issues.push(Issue::new(code, message));
}

fn required_number(record: &SampleRecord, name: &str, issues: &mut Vec<Issue>) -> Option<u64> {
    let Some(value) = record.metric(name).filter(|value| !value.is_empty()) else {
        issues.push(
            Issue::new("missing_field", format!("missing or empty {name}"))
                .at_sample(record.sample),
        );
        return None;
    };
    match value.parse::<u64>() {
        Ok(value) => Some(value),
        Err(_) => {
            issues.push(
                Issue::new(
                    "invalid_field",
                    format!("{name} is not an unsigned integer: {value}"),
                )
                .at_sample(record.sample),
            );
            None
        }
    }
}

fn status_for(issues: &[Issue]) -> &'static str {
    if issues.iter().any(|issue| {
        !matches!(
            issue.code.as_str(),
            "no_samples" | "insufficient_samples" | "insufficient_duration" | "sampling_gap"
        )
    }) {
        "FAIL"
    } else if issues.is_empty() {
        "PASS"
    } else {
        "INCOMPLETE"
    }
}

pub fn analyze(
    records: &[SampleRecord],
    duration_override: Option<Duration>,
    interval_override: Option<Duration>,
) -> AcceptanceReport {
    let once = records.iter().find_map(|record| record.mode.as_deref()) == Some("once");
    let requested_duration_seconds = duration_override.map_or_else(
        || {
            records
                .iter()
                .find_map(|record| record.requested_duration_seconds)
                .unwrap_or(DEFAULT_DURATION)
        },
        |duration| duration.as_secs_f64(),
    );
    let requested_interval_seconds = interval_override.map_or_else(
        || {
            records
                .iter()
                .find_map(|record| record.requested_interval_seconds)
                .unwrap_or(DEFAULT_INTERVAL)
        },
        |duration| duration.as_secs_f64(),
    );
    let reachable_samples = records.iter().filter(|record| record.reachable).count();
    let first_local_time = records.first().map(|record| record.local_time);
    let last_local_time = records.last().map(|record| record.local_time);
    let observed_span_seconds = match (first_local_time, last_local_time) {
        (Some(first), Some(last)) if last >= first => last - first,
        _ => 0.0,
    };
    let maximum_gap_seconds = records
        .windows(2)
        .map(|pair| (pair[1].local_time - pair[0].local_time).max(0.0))
        .fold(0.0, f64::max);
    let mut baseline = BTreeMap::new();
    let mut previous_interface_values = BTreeMap::new();
    let mut issues = Vec::new();

    if records.is_empty() {
        incomplete(&mut issues, "no_samples", "log contains no samples");
    }
    if !once && (requested_duration_seconds <= 0.0 || !requested_duration_seconds.is_finite()) {
        issues.push(Issue::new(
            "invalid_duration",
            "sampling duration must be finite and positive",
        ));
    }
    if requested_interval_seconds <= 0.0 || !requested_interval_seconds.is_finite() {
        issues.push(Issue::new(
            "invalid_interval",
            "sampling interval must be positive",
        ));
    }

    for record in records {
        if !record.reachable {
            issues.push(
                Issue::new(
                    "device_unreachable",
                    record
                        .error
                        .clone()
                        .unwrap_or_else(|| "device was unreachable".to_string()),
                )
                .at_sample(record.sample),
            );
            continue;
        }

        if baseline.is_empty() {
            for name in BASELINE_FIELDS {
                match record.metric(name).filter(|value| !value.is_empty()) {
                    Some(value) => {
                        baseline.insert(name.to_string(), value);
                    }
                    None => issues.push(
                        Issue::new("missing_field", format!("missing or empty {name}"))
                            .at_sample(record.sample),
                    ),
                }
            }
        } else {
            for (name, expected) in &baseline {
                match record.metric(name).filter(|value| !value.is_empty()) {
                    Some(actual) if &actual == expected => {}
                    Some(actual) => issues.push(
                        Issue::new(
                            if name == "boot_id" {
                                "unexpected_reboot"
                            } else {
                                "baseline_drift"
                            },
                            format!("{name} changed from {expected} to {actual}"),
                        )
                        .at_sample(record.sample),
                    ),
                    None => issues.push(
                        Issue::new("missing_field", format!("missing or empty {name}"))
                            .at_sample(record.sample),
                    ),
                }
            }
        }

        if let Some(governor) = record
            .metric("cpufreq_governor")
            .filter(|value| !value.is_empty())
        {
            if governor != "userspace" {
                issues.push(
                    Issue::new("unexpected_governor", "expected userspace governor")
                        .at_sample(record.sample),
                );
            }
            if let Some(expected) = baseline.get("cpufreq_governor")
                && expected != &governor
            {
                issues.push(
                    Issue::new(
                        "baseline_drift",
                        format!("cpufreq_governor changed from {expected} to {governor}"),
                    )
                    .at_sample(record.sample),
                );
            } else {
                baseline.insert("cpufreq_governor".to_string(), governor);
            }
        }
        for (name, code, message) in [
            ("sata_crc", "sata_crc", "SATA CRC is nonzero"),
            (
                "critical_dmesg_count",
                "critical_kernel_log",
                "critical kernel log appeared",
            ),
        ] {
            if let Some(value) = required_number(record, name, &mut issues)
                && value != 0
            {
                issues.push(Issue::new(code, message).at_sample(record.sample));
            }
        }
        if record.metric("jellyfin_health").as_deref() != Some("healthy") {
            issues.push(
                Issue::new("unhealthy_jellyfin", "Jellyfin is not healthy")
                    .at_sample(record.sample),
            );
        }
        for name in INTERFACE_ERROR_FIELDS {
            if let Some(value) = required_number(record, name, &mut issues)
                && let Some(previous) = previous_interface_values.insert(name, value)
                && value > previous
            {
                issues.push(
                    Issue::new(
                        "interface_error_growth",
                        format!("{name} increased from {previous} to {value}"),
                    )
                    .at_sample(record.sample),
                );
            }
        }
        for name in INTERFACE_DROP_FIELDS {
            required_number(record, name, &mut issues);
        }
    }

    if !once && !records.is_empty() && requested_interval_seconds > 0.0 {
        let expected_samples = (requested_duration_seconds / requested_interval_seconds)
            .ceil()
            .max(1.0) as usize;
        if records.len() < expected_samples {
            incomplete(
                &mut issues,
                "insufficient_samples",
                format!(
                    "expected at least {expected_samples} samples, found {}",
                    records.len()
                ),
            );
        }
        let tolerance = (requested_interval_seconds * 0.2).max(5.0);
        if observed_span_seconds + requested_interval_seconds + tolerance
            < requested_duration_seconds
        {
            incomplete(
                &mut issues,
                "insufficient_duration",
                format!(
                    "observed {observed_span_seconds:.3} seconds with {requested_interval_seconds:.3}-second intervals; requested {requested_duration_seconds:.3} seconds"
                ),
            );
        }
        let maximum_allowed_gap = requested_interval_seconds * 1.5 + 5.0;
        if maximum_gap_seconds > maximum_allowed_gap {
            incomplete(
                &mut issues,
                "sampling_gap",
                format!(
                    "maximum gap {maximum_gap_seconds:.3} seconds exceeds {maximum_allowed_gap:.3} seconds"
                ),
            );
        }
    }

    AcceptanceReport {
        schema: 1,
        status: status_for(&issues).to_string(),
        samples: records.len(),
        reachable_samples,
        unreachable_samples: records.len() - reachable_samples,
        first_local_time,
        last_local_time,
        observed_span_seconds,
        requested_duration_seconds,
        requested_interval_seconds,
        maximum_gap_seconds,
        baseline,
        issues,
    }
}

fn human_report(report: &AcceptanceReport) -> String {
    let mut output = format!(
        "Status: {}\nSamples: {} ({} reachable, {} unreachable)\nObserved span: {:.3} seconds\nRequested duration: {:.3} seconds\nInterval: {:.3} seconds\nMaximum gap: {:.3} seconds\n",
        report.status,
        report.samples,
        report.reachable_samples,
        report.unreachable_samples,
        report.observed_span_seconds,
        report.requested_duration_seconds,
        report.requested_interval_seconds,
        report.maximum_gap_seconds,
    );
    for (name, value) in &report.baseline {
        output.push_str(&format!("Baseline {name}={value}\n"));
    }
    for issue in &report.issues {
        match issue.sample {
            Some(sample) => output.push_str(&format!(
                "{} (sample {sample}): {}\n",
                issue.code, issue.message
            )),
            None => output.push_str(&format!("{}: {}\n", issue.code, issue.message)),
        }
    }
    output
}

pub fn run(args: &ReportArgs) -> Result<Outcome> {
    let records = read_records(&args.input)?;
    let report = analyze(&records, args.duration, args.interval);
    let json = serde_json::to_string_pretty(&report)? + "\n";
    if let Some(output) = &args.output {
        if let Some(parent) = output
            .parent()
            .filter(|parent| !parent.as_os_str().is_empty())
        {
            fs::create_dir_all(parent)?;
        }
        fs::write(output, &json)?;
    }
    match args.format {
        OutputFormat::Human => print!("{}", human_report(&report)),
        OutputFormat::Json => print!("{json}"),
    }
    Ok(report.outcome())
}

#[cfg(test)]
mod tests {
    use std::{fs, time::Duration};

    use serde_json::Value;
    use tempfile::tempdir;

    use super::analyze;
    use crate::{Error, Outcome, model::SampleRecord, monitor::read_records};

    fn healthy(sample: u64, time: f64) -> SampleRecord {
        let mut record = SampleRecord::new(sample, time);
        record.reachable = true;
        record.mode = Some("duration".to_string());
        record.requested_duration_seconds = Some(10.0);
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

    fn complete() -> Vec<SampleRecord> {
        vec![healthy(1, 0.0), healthy(2, 5.0), healthy(3, 10.0)]
    }

    #[test]
    fn accepts_complete_duration_log() {
        let report = analyze(&complete(), None, None);
        assert_eq!(report.outcome(), Outcome::Pass);
        assert!(report.issues.is_empty());
    }

    #[test]
    fn accepts_one_shot_log() {
        let mut record = healthy(1, 0.0);
        record.mode = Some("once".to_string());
        record.requested_duration_seconds = Some(0.0);
        let report = analyze(&[record], None, None);
        assert_eq!(report.outcome(), Outcome::Pass);
    }

    #[test]
    fn accepts_stable_log_without_optional_governor() {
        let records = complete()
            .into_iter()
            .map(|mut record| {
                record.fields.remove("cpufreq_governor");
                record
            })
            .collect::<Vec<_>>();
        let report = analyze(&records, None, None);
        assert_eq!(report.outcome(), Outcome::Pass);
        assert!(!report.baseline.contains_key("cpufreq_governor"));
    }

    #[test]
    fn reports_short_log_as_incomplete() {
        let records = vec![healthy(1, 0.0), healthy(2, 5.0)];
        let report = analyze(&records, Some(Duration::from_secs(30)), None);
        assert_eq!(report.outcome(), Outcome::Incomplete);
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "insufficient_samples")
        );
    }

    #[test]
    fn reports_reboot_and_baseline_drift_as_failures() {
        let mut records = complete();
        records[1].fields.insert(
            "boot_id".to_string(),
            Value::String("different".to_string()),
        );
        records[2].fields.insert(
            "scpu_hz".to_string(),
            Value::String("900000000".to_string()),
        );
        let report = analyze(&records, None, None);
        assert_eq!(report.outcome(), Outcome::Fail);
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "unexpected_reboot")
        );
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "baseline_drift")
        );
    }

    #[test]
    fn reports_error_growth_and_unreachable_samples() {
        let mut records = complete();
        records[1]
            .fields
            .insert("eth0_rx_errors".to_string(), Value::String("2".to_string()));
        records[2].reachable = false;
        let report = analyze(&records, None, None);
        assert_eq!(report.outcome(), Outcome::Fail);
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "interface_error_growth")
        );
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "device_unreachable")
        );
    }

    #[test]
    fn records_drop_growth_without_treating_it_as_interface_errors() {
        let mut records = complete();
        records[1].fields.insert(
            "eth0_rx_dropped".to_string(),
            Value::String("20".to_string()),
        );
        let report = analyze(&records, None, None);
        assert_eq!(report.outcome(), Outcome::Pass);
    }

    #[test]
    fn reports_missing_fields_and_sampling_gaps() {
        let mut records = complete();
        records[1].fields.remove("cpudvs_uv");
        records[2].local_time = 20.0;
        let report = analyze(&records, None, None);
        assert_eq!(report.outcome(), Outcome::Fail);
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "missing_field")
        );
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "sampling_gap")
        );
    }

    #[test]
    fn rejects_invalid_duration_values() {
        for duration in [0.0, -1.0, f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
            let records = complete()
                .into_iter()
                .map(|mut record| {
                    record.requested_duration_seconds = Some(duration);
                    record
                })
                .collect::<Vec<_>>();
            let report = analyze(&records, None, None);
            assert_eq!(report.outcome(), Outcome::Fail, "duration={duration}");
            assert!(
                report
                    .issues
                    .iter()
                    .any(|issue| issue.code == "invalid_duration"),
                "duration={duration}"
            );
        }
    }

    #[test]
    fn rejects_malformed_jsonl() {
        let directory = tempdir().unwrap();
        let path = directory.path().join("bad.jsonl");
        fs::write(&path, "{not-json}\n").unwrap();
        assert!(matches!(read_records(&path), Err(Error::Input(_))));
    }

    #[test]
    fn empty_log_is_incomplete() {
        let report = analyze(&[], None, None);
        assert_eq!(report.outcome(), Outcome::Incomplete);
        assert_eq!(report.status, "INCOMPLETE");
    }
}
