use std::{collections::BTreeMap, fs, path::Path};

use serde::Serialize;

use crate::{
    Outcome, Result,
    cli::{OutputFormat, TrendsArgs},
    model::SampleRecord,
    monitor::read_records,
};

const BASELINE_FIELDS: [&str; 4] = ["boot_id", "scpu_hz", "cpudvs_uv", "cpufreq_governor"];
const COUNTER_FIELDS: [&str; 9] = [
    "eth0_rx_errors",
    "eth0_tx_errors",
    "eth0_rx_dropped",
    "eth0_tx_dropped",
    "eth1_rx_errors",
    "eth1_tx_errors",
    "eth1_rx_dropped",
    "eth1_tx_dropped",
    "sata_crc",
];

#[derive(Debug, Default, Serialize)]
pub struct MetricStats {
    pub valid_samples: usize,
    pub missing_samples: usize,
    pub invalid_samples: usize,
    pub first: Option<f64>,
    pub last: Option<f64>,
    pub min: Option<f64>,
    pub max: Option<f64>,
    pub net_change: Option<f64>,
    pub slope_per_hour: Option<f64>,
    pub r2: Option<f64>,
    pub residual_range: Option<f64>,
}

impl MetricStats {
    fn from_samples(samples: &[(f64, f64)]) -> Self {
        let mut stats = Self {
            valid_samples: samples.len(),
            first: samples.first().map(|sample| sample.1),
            last: samples.last().map(|sample| sample.1),
            min: samples.iter().map(|sample| sample.1).reduce(f64::min),
            max: samples.iter().map(|sample| sample.1).reduce(f64::max),
            ..Self::default()
        };
        stats.net_change = match (stats.first, stats.last) {
            (Some(first), Some(last)) => Some(last - first),
            _ => None,
        };
        if samples.len() < 2 {
            return stats;
        }
        let mean_x = samples.iter().map(|sample| sample.0).sum::<f64>() / samples.len() as f64;
        let mean_y = samples.iter().map(|sample| sample.1).sum::<f64>() / samples.len() as f64;
        let denominator = samples
            .iter()
            .map(|sample| (sample.0 - mean_x).powi(2))
            .sum::<f64>();
        if denominator == 0.0 {
            return stats;
        }
        let slope = samples
            .iter()
            .map(|sample| (sample.0 - mean_x) * (sample.1 - mean_y))
            .sum::<f64>()
            / denominator;
        let residuals = samples
            .iter()
            .map(|sample| sample.1 - (mean_y + slope * (sample.0 - mean_x)))
            .collect::<Vec<_>>();
        let residual_sum_squares = residuals.iter().map(|value| value.powi(2)).sum::<f64>();
        let total_sum_squares = samples
            .iter()
            .map(|sample| (sample.1 - mean_y).powi(2))
            .sum::<f64>();
        stats.slope_per_hour = Some(slope);
        stats.r2 =
            (total_sum_squares > 0.0).then_some(1.0 - residual_sum_squares / total_sum_squares);
        stats.residual_range = match (
            residuals.iter().copied().reduce(f64::min),
            residuals.iter().copied().reduce(f64::max),
        ) {
            (Some(min), Some(max)) => Some(max - min),
            _ => None,
        };
        stats
    }
}

#[derive(Debug, Default, Serialize)]
pub struct CounterStats {
    pub valid_samples: usize,
    pub missing_samples: usize,
    pub invalid_samples: usize,
    pub first: Option<u64>,
    pub last: Option<u64>,
    pub min: Option<u64>,
    pub max: Option<u64>,
    pub net_change: Option<i128>,
    pub increases: usize,
    pub decreases: usize,
}

impl CounterStats {
    fn from_samples(samples: &[u64]) -> Self {
        let mut stats = Self {
            valid_samples: samples.len(),
            first: samples.first().copied(),
            last: samples.last().copied(),
            min: samples.iter().copied().min(),
            max: samples.iter().copied().max(),
            ..Self::default()
        };
        stats.net_change = match (stats.first, stats.last) {
            (Some(first), Some(last)) => Some(i128::from(last) - i128::from(first)),
            _ => None,
        };
        stats.increases = samples.windows(2).filter(|pair| pair[1] > pair[0]).count();
        stats.decreases = samples.windows(2).filter(|pair| pair[1] < pair[0]).count();
        stats
    }
}

#[derive(Debug, Default, Serialize)]
pub struct ValueStats {
    pub present_samples: usize,
    pub missing_samples: usize,
    pub changes: usize,
    pub values: BTreeMap<String, usize>,
}

impl ValueStats {
    fn from_samples(samples: &[String]) -> Self {
        let mut values = BTreeMap::new();
        for sample in samples {
            *values.entry(sample.clone()).or_insert(0) += 1;
        }
        Self {
            present_samples: samples.len(),
            changes: samples.windows(2).filter(|pair| pair[0] != pair[1]).count(),
            values,
            ..Self::default()
        }
    }
}

#[derive(Debug, Serialize)]
pub struct TrendReport {
    pub schema: u32,
    pub input: String,
    pub samples: usize,
    pub reachable_samples: usize,
    pub unreachable_samples: usize,
    pub first_local_time: Option<f64>,
    pub last_local_time: Option<f64>,
    pub observed_span_seconds: f64,
    pub maximum_gap_seconds: f64,
    pub baseline: BTreeMap<String, ValueStats>,
    pub mem_available_kb: MetricStats,
    pub temperature_mc: MetricStats,
    pub load1: MetricStats,
    pub counters: BTreeMap<String, CounterStats>,
    pub services: BTreeMap<String, ValueStats>,
}

fn numeric_metric(records: &[&SampleRecord], name: &str) -> MetricStats {
    let mut samples = Vec::new();
    let mut missing_samples = 0;
    let mut invalid_samples = 0;
    for record in records {
        match record.metric(name).filter(|value| !value.is_empty()) {
            None => missing_samples += 1,
            Some(value) => match value.parse::<f64>() {
                Ok(value) if value.is_finite() => {
                    samples.push(((record.local_time - records[0].local_time) / 3600.0, value));
                }
                _ => invalid_samples += 1,
            },
        }
    }
    let mut stats = MetricStats::from_samples(&samples);
    stats.missing_samples = missing_samples;
    stats.invalid_samples = invalid_samples;
    stats
}

fn counter_metric(records: &[&SampleRecord], name: &str) -> CounterStats {
    let mut samples = Vec::new();
    let mut missing_samples = 0;
    let mut invalid_samples = 0;
    for record in records {
        match record.metric(name).filter(|value| !value.is_empty()) {
            None => missing_samples += 1,
            Some(value) => match value.parse::<u64>() {
                Ok(value) => samples.push(value),
                Err(_) => invalid_samples += 1,
            },
        }
    }
    let mut stats = CounterStats::from_samples(&samples);
    stats.missing_samples = missing_samples;
    stats.invalid_samples = invalid_samples;
    stats
}

fn value_metric(records: &[&SampleRecord], name: &str) -> ValueStats {
    let samples = records
        .iter()
        .filter_map(|record| record.metric(name).filter(|value| !value.is_empty()))
        .collect::<Vec<_>>();
    let mut stats = ValueStats::from_samples(&samples);
    stats.missing_samples = records.len() - samples.len();
    stats
}

fn load1(record: &SampleRecord) -> Option<f64> {
    record
        .metric("load")?
        .split_whitespace()
        .next()?
        .parse::<f64>()
        .ok()
        .filter(|value| value.is_finite())
}

pub fn analyze(input: &Path, records: &[SampleRecord]) -> TrendReport {
    let reachable = records
        .iter()
        .filter(|record| record.reachable)
        .collect::<Vec<_>>();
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
    let mut load_records = Vec::new();
    let mut missing_load = 0;
    let mut invalid_load = 0;
    for record in &reachable {
        match record.metric("load").filter(|value| !value.is_empty()) {
            None => missing_load += 1,
            Some(_) => match load1(record) {
                Some(value) => {
                    load_records.push((
                        (record.local_time - reachable[0].local_time) / 3600.0,
                        value,
                    ));
                }
                None => invalid_load += 1,
            },
        }
    }
    let mut load = MetricStats::from_samples(&load_records);
    load.missing_samples = missing_load;
    load.invalid_samples = invalid_load;

    TrendReport {
        schema: 1,
        input: input.display().to_string(),
        samples: records.len(),
        reachable_samples: reachable.len(),
        unreachable_samples: records.len() - reachable.len(),
        first_local_time,
        last_local_time,
        observed_span_seconds,
        maximum_gap_seconds,
        baseline: BASELINE_FIELDS
            .iter()
            .map(|name| (name.to_string(), value_metric(&reachable, name)))
            .collect(),
        mem_available_kb: numeric_metric(&reachable, "mem_available_kb"),
        temperature_mc: numeric_metric(&reachable, "temperature_mc"),
        load1: load,
        counters: COUNTER_FIELDS
            .iter()
            .map(|name| (name.to_string(), counter_metric(&reachable, name)))
            .collect(),
        services: [(
            "jellyfin_health".to_string(),
            value_metric(&reachable, "jellyfin_health"),
        )]
        .into_iter()
        .collect(),
    }
}

fn human_report(report: &TrendReport) -> String {
    let mut output = format!(
        "Input: {}\nSamples: {} ({} reachable, {} unreachable)\nObserved span: {:.3} seconds\nMaximum gap: {:.3} seconds\n",
        report.input,
        report.samples,
        report.reachable_samples,
        report.unreachable_samples,
        report.observed_span_seconds,
        report.maximum_gap_seconds,
    );
    for (name, values) in &report.baseline {
        output.push_str(&format!(
            "Baseline {name}: {} changes, {:?}\n",
            values.changes, values.values
        ));
    }
    for (name, metric) in [
        ("mem_available_kb", &report.mem_available_kb),
        ("temperature_mc", &report.temperature_mc),
        ("load1", &report.load1),
    ] {
        output.push_str(&format!(
            "{name}: samples={}, min={:?}, max={:?}, net={:?}, slope/hour={:?}, r2={:?}, residual_range={:?}\n",
            metric.valid_samples,
            metric.min,
            metric.max,
            metric.net_change,
            metric.slope_per_hour,
            metric.r2,
            metric.residual_range,
        ));
    }
    for (name, counter) in &report.counters {
        output.push_str(&format!(
            "Counter {name}: first={:?}, last={:?}, net={:?}, increases={}, decreases={}\n",
            counter.first, counter.last, counter.net_change, counter.increases, counter.decreases,
        ));
    }
    for (name, service) in &report.services {
        output.push_str(&format!("Service {name}: {:?}\n", service.values));
    }
    output
}

pub fn run(args: &TrendsArgs) -> Result<Outcome> {
    let mut reports = Vec::new();
    for input in &args.inputs {
        reports.push(analyze(input, &read_records(input)?));
    }
    let json = serde_json::to_string_pretty(&reports)? + "\n";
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
        OutputFormat::Human => {
            for report in &reports {
                print!("{}", human_report(report));
            }
        }
        OutputFormat::Json => print!("{json}"),
    }
    if reports.iter().any(|report| report.samples == 0) {
        Ok(Outcome::Incomplete)
    } else {
        Ok(Outcome::Pass)
    }
}

#[cfg(test)]
mod tests {
    use std::{fs, path::Path};

    use serde_json::Value;
    use tempfile::tempdir;

    use super::analyze;
    use crate::{Error, model::SampleRecord, monitor::read_records};

    fn record(sample: u64, time: f64, memory: &str) -> SampleRecord {
        let mut record = SampleRecord::new(sample, time);
        record.reachable = true;
        for (name, value) in [
            ("boot_id", "abc"),
            ("scpu_hz", "800000000"),
            ("cpudvs_uv", "875000"),
            ("cpufreq_governor", "userspace"),
            ("mem_available_kb", memory),
            ("temperature_mc", "75000"),
            ("load", "0.10 0.20 0.30"),
            ("eth0_rx_errors", "0"),
            ("eth0_tx_errors", "0"),
            ("eth0_rx_dropped", "10"),
            ("eth0_tx_dropped", "0"),
            ("eth1_rx_errors", "0"),
            ("eth1_tx_errors", "0"),
            ("eth1_rx_dropped", "0"),
            ("eth1_tx_dropped", "0"),
            ("sata_crc", "0"),
            ("jellyfin_health", "healthy"),
        ] {
            record
                .fields
                .insert(name.to_string(), Value::String(value.to_string()));
        }
        record
    }

    #[test]
    fn stable_counters_and_memory_have_no_growth() {
        let records = vec![
            record(1, 0.0, "1000"),
            record(2, 1800.0, "1000"),
            record(3, 3600.0, "1000"),
        ];
        let report = analyze(Path::new("stable.jsonl"), &records);
        assert_eq!(report.samples, 3);
        assert_eq!(report.observed_span_seconds, 3600.0);
        assert_eq!(report.mem_available_kb.net_change, Some(0.0));
        assert_eq!(report.mem_available_kb.slope_per_hour, Some(0.0));
        assert_eq!(report.counters["eth0_rx_errors"].net_change, Some(0));
        assert_eq!(report.counters["eth0_rx_errors"].increases, 0);
        assert_eq!(report.services["jellyfin_health"].values["healthy"], 3);
    }

    #[test]
    fn reports_linear_memory_growth_and_counter_deltas() {
        let mut records = vec![
            record(1, 0.0, "1000"),
            record(2, 1800.0, "900"),
            record(3, 3600.0, "800"),
        ];
        records[1]
            .fields
            .insert("eth0_rx_errors".to_string(), Value::String("2".to_string()));
        records[2]
            .fields
            .insert("eth0_rx_errors".to_string(), Value::String("5".to_string()));
        let report = analyze(Path::new("growth.jsonl"), &records);
        assert_eq!(report.mem_available_kb.min, Some(800.0));
        assert_eq!(report.mem_available_kb.max, Some(1000.0));
        assert_eq!(report.mem_available_kb.net_change, Some(-200.0));
        assert_eq!(report.mem_available_kb.slope_per_hour, Some(-200.0));
        assert!((report.mem_available_kb.r2.unwrap() - 1.0).abs() < 1e-12);
        let errors = &report.counters["eth0_rx_errors"];
        assert_eq!(errors.net_change, Some(5));
        assert_eq!(errors.increases, 2);
        assert_eq!(errors.decreases, 0);
    }

    #[test]
    fn reboot_is_visible_and_counter_reset_is_not_negative_growth() {
        let mut records = vec![record(1, 0.0, "1000"), record(2, 1800.0, "1000")];
        records[1].fields.insert(
            "boot_id".to_string(),
            Value::String("restarted".to_string()),
        );
        records[1].fields.insert(
            "eth0_rx_dropped".to_string(),
            Value::String("2".to_string()),
        );
        let report = analyze(Path::new("reboot.jsonl"), &records);
        assert_eq!(report.baseline["boot_id"].changes, 1);
        assert_eq!(report.baseline["boot_id"].values.len(), 2);
        assert_eq!(report.counters["eth0_rx_dropped"].net_change, Some(-8));
        assert_eq!(report.counters["eth0_rx_dropped"].decreases, 1);
        assert_eq!(report.counters["eth0_rx_dropped"].increases, 0);
    }

    #[test]
    fn counts_missing_and_invalid_fields() {
        let mut records = vec![record(1, 0.0, "1000"), record(2, 1800.0, "900")];
        records[0].fields.remove("mem_available_kb");
        records[1].fields.insert(
            "temperature_mc".to_string(),
            Value::String("invalid".to_string()),
        );
        let report = analyze(Path::new("missing.jsonl"), &records);
        assert_eq!(report.mem_available_kb.valid_samples, 1);
        assert_eq!(report.mem_available_kb.missing_samples, 1);
        assert_eq!(report.mem_available_kb.slope_per_hour, None);
        assert_eq!(report.temperature_mc.valid_samples, 1);
        assert_eq!(report.temperature_mc.invalid_samples, 1);
    }

    #[test]
    fn rejects_malformed_jsonl() {
        let directory = tempdir().unwrap();
        let path = directory.path().join("bad.jsonl");
        fs::write(&path, "{not-json}\n").unwrap();
        assert!(matches!(read_records(&path), Err(Error::Input(_))));
    }
}
