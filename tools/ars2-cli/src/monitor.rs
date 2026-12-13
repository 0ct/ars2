use std::{
    collections::BTreeMap,
    fs::{self, File, OpenOptions},
    io::{BufWriter, Write},
    path::{Path, PathBuf},
    thread,
    time::{Duration, SystemTime, UNIX_EPOCH},
};

use crate::{
    Error, Outcome, Result,
    cli::MonitorArgs,
    model::SampleRecord,
    ssh::{RemoteExecutor, SshExecutor, collect},
};

const BASELINE_FIELDS: [&str; 4] = ["boot_id", "scpu_hz", "cpudvs_uv", "cpufreq_governor"];

#[derive(Debug)]
struct ResumeState {
    records: Vec<SampleRecord>,
    next_sample: u64,
    consecutive_failures: u32,
    baseline: Option<BTreeMap<String, String>>,
    session_start: Option<f64>,
}

impl ResumeState {
    fn new(records: Vec<SampleRecord>) -> Self {
        let next_sample = records
            .iter()
            .map(|record| record.sample)
            .max()
            .unwrap_or(0)
            .saturating_add(1);
        let consecutive_failures = records
            .iter()
            .rev()
            .take_while(|record| !record.reachable)
            .count() as u32;
        let baseline = records
            .iter()
            .find(|record| record.reachable)
            .and_then(|record| {
                let baseline = BASELINE_FIELDS
                    .iter()
                    .map(|name| record.metric(name).map(|value| (name.to_string(), value)))
                    .collect::<Option<BTreeMap<_, _>>>()?;
                if baseline.values().any(|value| value.is_empty()) {
                    None
                } else {
                    Some(baseline)
                }
            });
        let session_start = records.first().map(|record| record.local_time);
        Self {
            records,
            next_sample,
            consecutive_failures,
            baseline,
            session_start,
        }
    }
}

fn now() -> Result<f64> {
    Ok(SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_err(|error| Error::Input(format!("system clock is before Unix epoch: {error}")))?
        .as_secs_f64())
}

pub fn read_records(path: &Path) -> Result<Vec<SampleRecord>> {
    let content = fs::read_to_string(path)
        .map_err(|error| Error::Input(format!("cannot read {}: {error}", path.display())))?;
    let mut records = Vec::new();
    for (index, line) in content.lines().enumerate() {
        if line.trim().is_empty() {
            continue;
        }
        let record = serde_json::from_str::<SampleRecord>(line).map_err(|error| {
            Error::Input(format!(
                "invalid JSONL at {}:{}: {error}",
                path.display(),
                index + 1
            ))
        })?;
        records.push(record);
    }
    Ok(records)
}

fn prepare_log(path: &Path) -> Result<ResumeState> {
    if !path.exists() {
        if let Some(parent) = path
            .parent()
            .filter(|parent| !parent.as_os_str().is_empty())
        {
            fs::create_dir_all(parent)?;
        }
        return Ok(ResumeState::new(Vec::new()));
    }

    let bytes = fs::read(path)?;
    if bytes.is_empty() || bytes.ends_with(b"\n") {
        return Ok(ResumeState::new(read_records(path)?));
    }

    let last_newline = bytes.iter().rposition(|byte| *byte == b'\n');
    let tail_start = last_newline.map_or(0, |position| position + 1);
    let tail = &bytes[tail_start..];
    if serde_json::from_slice::<SampleRecord>(tail).is_ok() {
        let mut file = OpenOptions::new().append(true).open(path)?;
        file.write_all(b"\n")?;
        file.flush()?;
        return Ok(ResumeState::new(read_records(path)?));
    }

    let backup = interrupted_backup_path(path);
    if backup.exists() {
        return Err(Error::Input(format!(
            "interrupted-tail backup already exists: {}",
            backup.display()
        )));
    }
    fs::write(&backup, tail)?;
    let file = OpenOptions::new().write(true).open(path)?;
    file.set_len(tail_start as u64)?;
    file.sync_all()?;
    eprintln!(
        "Recovered incomplete JSONL tail; original bytes saved to {}",
        backup.display()
    );
    Ok(ResumeState::new(read_records(path)?))
}

fn interrupted_backup_path(path: &Path) -> PathBuf {
    let mut value = path.as_os_str().to_os_string();
    value.push(".interrupted");
    PathBuf::from(value)
}

fn validate_resume(args: &MonitorArgs, state: &ResumeState) -> Result<()> {
    let mode = if args.once { "once" } else { "duration" };
    let duration = if args.once {
        0.0
    } else {
        args.duration.as_secs_f64()
    };
    if let Some(record) = state.records.iter().find(|record| record.mode.is_some()) {
        if record.mode.as_deref() != Some(mode) {
            return Err(Error::Input(
                "cannot resume a log with a different monitor mode; use a new output file"
                    .to_string(),
            ));
        }
        if let Some(previous) = record.requested_duration_seconds
            && (previous - duration).abs() > 0.001
        {
            return Err(Error::Input(
                "cannot resume a log with a different duration; use a new output file".to_string(),
            ));
        }
        if let Some(previous) = record.requested_interval_seconds
            && (previous - args.interval.as_secs_f64()).abs() > 0.001
        {
            return Err(Error::Input(
                "cannot resume a log with a different interval; use a new output file".to_string(),
            ));
        }
    }
    Ok(())
}

fn baseline_from(record: &SampleRecord) -> Result<BTreeMap<String, String>> {
    BASELINE_FIELDS
        .iter()
        .map(|name| {
            record
                .metric(name)
                .filter(|value| !value.is_empty())
                .map(|value| (name.to_string(), value))
                .ok_or_else(|| Error::Validation(format!("missing {name}")))
        })
        .collect()
}

fn validate_record(record: &SampleRecord, baseline: &BTreeMap<String, String>) -> Result<()> {
    for (name, expected) in baseline {
        let actual = record
            .metric(name)
            .filter(|value| !value.is_empty())
            .ok_or_else(|| Error::Validation(format!("missing {name}")))?;
        if &actual != expected {
            return Err(Error::Validation(format!(
                "unexpected {name} change: expected {expected}, found {actual}"
            )));
        }
    }
    if record.metric("cpufreq_governor").as_deref() != Some("userspace") {
        return Err(Error::Validation("unexpected cpufreq governor".to_string()));
    }
    if record.metric("sata_crc").as_deref() != Some("0") {
        return Err(Error::Validation(
            "SATA CRC increased or missing".to_string(),
        ));
    }
    if record.metric("critical_dmesg_count").as_deref() != Some("0") {
        return Err(Error::Validation(
            "critical kernel log appeared".to_string(),
        ));
    }
    if record.metric("jellyfin_health").as_deref() != Some("healthy") {
        return Err(Error::Validation("Jellyfin is not healthy".to_string()));
    }
    Ok(())
}

fn write_record(writer: &mut BufWriter<File>, record: &SampleRecord) -> Result<()> {
    let encoded = serde_json::to_string(record)?;
    writer.write_all(encoded.as_bytes())?;
    writer.write_all(b"\n")?;
    writer.flush()?;
    println!("{encoded}");
    Ok(())
}

pub fn run(args: &MonitorArgs) -> Result<Outcome> {
    if args.max_failures == 0 {
        return Err(Error::Input(
            "max-failures must be greater than zero".to_string(),
        ));
    }
    let mut executor = SshExecutor::new(&args.connection)?;
    run_with(args, &mut executor, &mut thread::sleep, &mut now)
}

fn run_with(
    args: &MonitorArgs,
    executor: &mut dyn RemoteExecutor,
    sleep: &mut dyn FnMut(Duration),
    clock: &mut dyn FnMut() -> Result<f64>,
) -> Result<Outcome> {
    let mut state = prepare_log(&args.output)?;
    validate_resume(args, &state)?;
    let mode = if args.once { "once" } else { "duration" };
    let requested_duration = if args.once {
        0.0
    } else {
        args.duration.as_secs_f64()
    };
    let session_start = state.session_start.unwrap_or(clock()?);
    let file = OpenOptions::new()
        .create(true)
        .append(true)
        .open(&args.output)?;
    let mut writer = BufWriter::new(file);
    let mut preflight_complete = false;

    loop {
        let mut record = SampleRecord::new(state.next_sample, clock()?);
        state.next_sample = state.next_sample.saturating_add(1);
        record.mode = Some(mode.to_string());
        record.requested_duration_seconds = Some(requested_duration);
        record.requested_interval_seconds = Some(args.interval.as_secs_f64());

        match collect(executor, &mut preflight_complete) {
            Ok(fields) => {
                record.reachable = true;
                record.fields = fields;
                state.consecutive_failures = 0;
                if state.baseline.is_none() {
                    state.baseline = Some(baseline_from(&record)?);
                }
                let baseline = state.baseline.as_ref().expect("baseline initialized");
                record.baseline_boot_id = baseline.get("boot_id").cloned();
                write_record(&mut writer, &record)?;
                validate_record(&record, baseline)?;
            }
            Err(error) => {
                state.consecutive_failures = state.consecutive_failures.saturating_add(1);
                record.error = Some(error.to_string());
                record.consecutive_failures = Some(state.consecutive_failures);
                write_record(&mut writer, &record)?;
                if args.once {
                    return Err(Error::Validation(format!(
                        "one read-only ARS2 sample failed: {error}"
                    )));
                }
                if state.consecutive_failures >= args.max_failures {
                    return Err(Error::Validation(format!(
                        "device unreachable for {} consecutive samples",
                        state.consecutive_failures
                    )));
                }
            }
        }

        if args.once {
            println!("PASS: one read-only ARS2 sample");
            return Ok(Outcome::Pass);
        }
        let current = clock()?;
        let end = session_start + args.duration.as_secs_f64();
        if current >= end {
            println!("PASS: ARS2 stability sampling completed");
            return Ok(Outcome::Pass);
        }
        sleep(Duration::from_secs_f64(
            (end - current).min(args.interval.as_secs_f64()),
        ));
    }
}

#[cfg(test)]
mod tests {
    use std::{cell::Cell, collections::VecDeque, fs, rc::Rc, time::Duration};

    use tempfile::tempdir;

    use super::{prepare_log, run_with};
    use crate::{
        Error, Outcome, Result,
        cli::{ConnectionArgs, MonitorArgs},
        model::SampleRecord,
        ssh::{RemoteExecutor, RemoteOutput},
    };

    const HEALTHY: &str = "boot_id=abc\nscpu_hz=800000000\ncpudvs_uv=875000\ncpufreq_governor=userspace\nsata_crc=0\ncritical_dmesg_count=0\njellyfin_health=healthy\n";

    struct FakeExecutor {
        outputs: VecDeque<RemoteOutput>,
        preflight_calls: usize,
    }

    impl RemoteExecutor for FakeExecutor {
        fn execute(&mut self, _command: &str, input: Option<&str>) -> Result<RemoteOutput> {
            if input.is_some() {
                self.preflight_calls += 1;
                return Ok(RemoteOutput {
                    status: 0,
                    stdout: String::new(),
                    stderr: String::new(),
                });
            }
            self.outputs
                .pop_front()
                .ok_or_else(|| Error::Validation("no fake SSH output configured".to_string()))
        }
    }

    fn output(status: i32, stdout: &str, stderr: &str) -> RemoteOutput {
        RemoteOutput {
            status,
            stdout: stdout.to_string(),
            stderr: stderr.to_string(),
        }
    }

    fn args(path: &std::path::Path) -> MonitorArgs {
        MonitorArgs {
            connection: ConnectionArgs {
                host: "test".to_string(),
                key: path.join("unused-key"),
                connect_timeout: 5,
                command_timeout: 25,
            },
            output: path.join("samples.jsonl"),
            duration: Duration::from_secs(10),
            interval: Duration::from_secs(5),
            once: true,
            max_failures: 3,
        }
    }

    #[test]
    fn once_writes_valid_sample_and_resumes() {
        let directory = tempdir().unwrap();
        let arguments = args(directory.path());
        let mut executor = FakeExecutor {
            outputs: VecDeque::from([output(0, HEALTHY, ""), output(0, HEALTHY, "")]),
            preflight_calls: 0,
        };
        run_with(&arguments, &mut executor, &mut |_| {}, &mut || Ok(100.0)).unwrap();
        run_with(&arguments, &mut executor, &mut |_| {}, &mut || Ok(200.0)).unwrap();
        let records = super::read_records(&arguments.output).unwrap();
        assert_eq!(records.len(), 2);
        assert_eq!(records[1].sample, 2);
        assert_eq!(records[1].baseline_boot_id.as_deref(), Some("abc"));
    }

    #[test]
    fn once_records_unreachable_error() {
        let directory = tempdir().unwrap();
        let arguments = args(directory.path());
        let mut executor = FakeExecutor {
            outputs: VecDeque::from([output(255, "", "unreachable")]),
            preflight_calls: 0,
        };
        let result = run_with(&arguments, &mut executor, &mut |_| {}, &mut || Ok(100.0));
        assert!(matches!(result, Err(Error::Validation(_))));
        let records = super::read_records(&arguments.output).unwrap();
        assert!(!records[0].reachable);
        assert!(records[0].error.as_deref().unwrap().contains("unreachable"));
    }

    #[test]
    fn recovers_incomplete_tail_without_losing_evidence() {
        let directory = tempdir().unwrap();
        let path = directory.path().join("samples.jsonl");
        let mut record = SampleRecord::new(1, 100.0);
        record.mode = Some("once".to_string());
        let valid = serde_json::to_string(&record).unwrap();
        fs::write(&path, format!("{valid}\n{{\"sample\":")).unwrap();
        let state = prepare_log(&path).unwrap();
        assert_eq!(state.records.len(), 1);
        assert_eq!(
            fs::read_to_string(directory.path().join("samples.jsonl.interrupted")).unwrap(),
            "{\"sample\":"
        );
        assert!(fs::read_to_string(path).unwrap().ends_with('\n'));
    }

    #[test]
    fn duration_mode_stops_after_configured_time() {
        let directory = tempdir().unwrap();
        let mut arguments = args(directory.path());
        arguments.once = false;
        let mut executor = FakeExecutor {
            outputs: VecDeque::from([
                output(0, HEALTHY, ""),
                output(0, HEALTHY, ""),
                output(0, HEALTHY, ""),
            ]),
            preflight_calls: 0,
        };
        let time = Rc::new(Cell::new(100.0));
        let clock_time = Rc::clone(&time);
        let sleep_time = Rc::clone(&time);
        let mut clock = || Ok(clock_time.get());
        let mut sleep = |duration: Duration| {
            sleep_time.set(sleep_time.get() + duration.as_secs_f64());
        };
        let outcome = run_with(&arguments, &mut executor, &mut sleep, &mut clock).unwrap();
        assert_eq!(outcome, Outcome::Pass);
        assert_eq!(super::read_records(&arguments.output).unwrap().len(), 3);
        assert_eq!(executor.preflight_calls, 1);
    }
}
