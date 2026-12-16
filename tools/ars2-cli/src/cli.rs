use std::{path::PathBuf, time::Duration};

use clap::{Args, Parser, Subcommand, ValueEnum};

#[derive(Debug, Parser)]
#[command(
    name = "ars2",
    version,
    about = "Read-only ARS2 acceptance and release verification"
)]
pub struct Cli {
    #[command(subcommand)]
    pub command: Commands,
}

#[derive(Debug, Subcommand)]
pub enum Commands {
    Doctor(DoctorArgs),
    Monitor(MonitorArgs),
    Report(ReportArgs),
    Trends(TrendsArgs),
    VerifyRelease(VerifyReleaseArgs),
}

#[derive(Clone, Copy, Debug, Default, Eq, PartialEq, ValueEnum)]
pub enum OutputFormat {
    #[default]
    Human,
    Json,
}

#[derive(Args, Debug)]
pub struct DoctorArgs {
    #[command(flatten)]
    pub connection: ConnectionArgs,
    #[arg(long, value_enum, default_value_t)]
    pub format: OutputFormat,
}

#[derive(Args, Clone, Debug)]
pub struct ConnectionArgs {
    #[arg(long, default_value = "192.168.100.1")]
    pub host: String,
    #[arg(long)]
    pub key: PathBuf,
    #[arg(long, default_value_t = 5)]
    pub connect_timeout: u64,
    #[arg(long, default_value_t = 25)]
    pub command_timeout: u64,
}

#[derive(Args, Debug)]
pub struct MonitorArgs {
    #[command(flatten)]
    pub connection: ConnectionArgs,
    #[arg(long, default_value = "ars2-stability.jsonl")]
    pub output: PathBuf,
    #[arg(long, default_value = "24h", value_parser = parse_duration)]
    pub duration: Duration,
    #[arg(long, default_value = "5m", value_parser = parse_duration)]
    pub interval: Duration,
    #[arg(long)]
    pub once: bool,
    #[arg(long, default_value_t = 3)]
    pub max_failures: u32,
}

#[derive(Args, Debug)]
pub struct ReportArgs {
    pub input: PathBuf,
    #[arg(long, value_enum, default_value_t)]
    pub format: OutputFormat,
    #[arg(long)]
    pub output: Option<PathBuf>,
    #[arg(long, value_parser = parse_duration)]
    pub duration: Option<Duration>,
    #[arg(long, value_parser = parse_duration)]
    pub interval: Option<Duration>,
}

#[derive(Args, Debug)]
pub struct TrendsArgs {
    #[arg(required = true)]
    pub inputs: Vec<PathBuf>,
    #[arg(long, value_enum, default_value_t)]
    pub format: OutputFormat,
    #[arg(long)]
    pub output: Option<PathBuf>,
}

#[derive(Args, Debug)]
pub struct VerifyReleaseArgs {
    pub directory: PathBuf,
    #[arg(long, value_enum, default_value_t)]
    pub format: OutputFormat,
    #[arg(long)]
    pub output: Option<PathBuf>,
}

pub fn parse_duration(value: &str) -> std::result::Result<Duration, String> {
    let duration = if value.chars().all(|c| c.is_ascii_digit() || c == '.') {
        value
            .parse::<f64>()
            .ok()
            .filter(|seconds| seconds.is_finite() && *seconds > 0.0)
            .map(Duration::from_secs_f64)
            .ok_or_else(|| "duration must be a positive number of seconds".to_string())?
    } else {
        humantime::parse_duration(value).map_err(|error| error.to_string())?
    };
    if duration.is_zero() {
        return Err("duration must be greater than zero".to_string());
    }
    Ok(duration)
}

#[cfg(test)]
mod tests {
    use super::parse_duration;
    use std::time::Duration;

    #[test]
    fn parses_human_and_numeric_durations() {
        assert_eq!(parse_duration("24h").unwrap(), Duration::from_secs(86400));
        assert_eq!(parse_duration("1.5").unwrap(), Duration::from_millis(1500));
        assert!(parse_duration("0").is_err());
        assert!(parse_duration("never").is_err());
    }
}
