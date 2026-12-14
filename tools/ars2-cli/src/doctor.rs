use std::collections::BTreeMap;

use serde_json::{Value, json};

use crate::{
    Outcome, Result,
    cli::{DoctorArgs, OutputFormat},
    model::Issue,
    ssh::{SshExecutor, collect},
};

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

fn required<'a>(
    fields: &'a BTreeMap<String, Value>,
    name: &str,
    issues: &mut Vec<Issue>,
) -> Option<&'a str> {
    match fields
        .get(name)
        .and_then(Value::as_str)
        .filter(|v| !v.is_empty())
    {
        Some(value) => Some(value),
        None => {
            issues.push(Issue::new(
                "missing_field",
                format!("missing or empty {name}"),
            ));
            None
        }
    }
}

fn number<T: std::str::FromStr>(
    fields: &BTreeMap<String, Value>,
    name: &str,
    issues: &mut Vec<Issue>,
) -> Option<T> {
    required(fields, name, issues).and_then(|value| match value.parse::<T>() {
        Ok(value) => Some(value),
        Err(_) => {
            issues.push(Issue::new(
                "invalid_field",
                format!("{name} is not a valid number: {value}"),
            ));
            None
        }
    })
}

pub fn validate(fields: &BTreeMap<String, Value>) -> Vec<Issue> {
    let mut issues = Vec::new();
    required(fields, "boot_id", &mut issues);
    required(fields, "load", &mut issues);

    if let Some(cpu_count) = number::<u32>(fields, "cpu_count", &mut issues)
        && cpu_count != 4
    {
        issues.push(Issue::new(
            "unexpected_cpu_count",
            format!("expected 4 CPUs, found {cpu_count}"),
        ));
    }
    if let Some(online) = required(fields, "cpu_online", &mut issues)
        && online != "0-3"
    {
        issues.push(Issue::new(
            "unexpected_cpu_online",
            format!("expected CPUs 0-3 online, found {online}"),
        ));
    }
    number::<f64>(fields, "uptime_seconds", &mut issues);
    number::<u64>(fields, "mem_available_kb", &mut issues);
    number::<i64>(fields, "temperature_mc", &mut issues);
    number::<u64>(fields, "scpu_hz", &mut issues);
    number::<u64>(fields, "cpudvs_uv", &mut issues);

    if let Some(governor) = fields
        .get("cpufreq_governor")
        .and_then(Value::as_str)
        .filter(|value| !value.is_empty())
        && governor != "userspace"
    {
        issues.push(Issue::new(
            "unexpected_governor",
            format!("expected userspace governor, found {governor}"),
        ));
    }
    if let Some(health) = required(fields, "jellyfin_health", &mut issues)
        && health != "healthy"
    {
        issues.push(Issue::new(
            "unhealthy_jellyfin",
            format!("Jellyfin is {health}"),
        ));
    }

    for name in INTERFACE_ERROR_FIELDS {
        if let Some(value) = number::<u64>(fields, name, &mut issues)
            && value != 0
        {
            issues.push(Issue::new(
                "interface_errors",
                format!("{name} is {value}, expected 0"),
            ));
        }
    }
    for name in INTERFACE_DROP_FIELDS {
        number::<u64>(fields, name, &mut issues);
    }
    for name in ["sata_crc", "critical_dmesg_count"] {
        if let Some(value) = number::<u64>(fields, name, &mut issues)
            && value != 0
        {
            issues.push(Issue::new(
                "unexpected_errors",
                format!("{name} is {value}, expected 0"),
            ));
        }
    }
    issues
}

pub fn run(args: &DoctorArgs) -> Result<Outcome> {
    let mut executor = SshExecutor::new(&args.connection)?;
    let fields = collect(&mut executor, &mut false)?;
    let issues = validate(&fields);
    let outcome = if issues.is_empty() {
        Outcome::Pass
    } else {
        Outcome::Fail
    };
    let status = if outcome == Outcome::Pass {
        "PASS"
    } else {
        "FAIL"
    };

    match args.format {
        OutputFormat::Human => {
            for (name, value) in &fields {
                println!("{name}={}", value.as_str().unwrap_or(&value.to_string()));
            }
            for issue in &issues {
                eprintln!("{}: {}", issue.code, issue.message);
            }
            println!("{status}: ARS2 doctor");
        }
        OutputFormat::Json => {
            println!(
                "{}",
                serde_json::to_string_pretty(&json!({
                    "status": status,
                    "metrics": fields,
                    "issues": issues,
                }))?
            );
        }
    }
    Ok(outcome)
}

#[cfg(test)]
mod tests {
    use std::collections::BTreeMap;

    use serde_json::Value;

    use super::validate;

    pub fn healthy_fields() -> BTreeMap<String, Value> {
        [
            ("boot_id", "abc"),
            ("uptime_seconds", "1200.5"),
            ("cpu_count", "4"),
            ("cpu_online", "0-3"),
            ("load", "0.1 0.2 0.3"),
            ("mem_available_kb", "2000000"),
            ("temperature_mc", "70000"),
            ("cpufreq_governor", "userspace"),
            ("scpu_hz", "800000000"),
            ("cpudvs_uv", "875000"),
            ("eth0_rx_errors", "0"),
            ("eth0_tx_errors", "0"),
            ("eth0_rx_dropped", "0"),
            ("eth0_tx_dropped", "0"),
            ("eth1_rx_errors", "0"),
            ("eth1_tx_errors", "0"),
            ("eth1_rx_dropped", "0"),
            ("eth1_tx_dropped", "0"),
            ("sata_crc", "0"),
            ("jellyfin_health", "healthy"),
            ("critical_dmesg_count", "0"),
        ]
        .into_iter()
        .map(|(name, value)| (name.to_string(), Value::String(value.to_string())))
        .collect()
    }

    #[test]
    fn accepts_healthy_device() {
        assert!(validate(&healthy_fields()).is_empty());
    }

    #[test]
    fn rejects_missing_and_unhealthy_fields() {
        let mut fields = healthy_fields();
        fields.remove("scpu_hz");
        fields.insert(
            "jellyfin_health".to_string(),
            Value::String("starting".to_string()),
        );
        fields.insert("sata_crc".to_string(), Value::String("2".to_string()));
        let issues = validate(&fields);
        assert!(issues.iter().any(|issue| issue.message.contains("scpu_hz")));
        assert!(
            issues
                .iter()
                .any(|issue| issue.code == "unhealthy_jellyfin")
        );
        assert!(
            issues
                .iter()
                .any(|issue| issue.message.contains("sata_crc"))
        );
    }

    #[test]
    fn accepts_historical_drops_but_rejects_interface_errors() {
        let mut fields = healthy_fields();
        fields.insert(
            "eth0_rx_dropped".to_string(),
            Value::String("49728".to_string()),
        );
        assert!(validate(&fields).is_empty());
        fields.insert("eth0_rx_errors".to_string(), Value::String("1".to_string()));
        assert!(
            validate(&fields)
                .iter()
                .any(|issue| issue.code == "interface_errors")
        );
    }

    #[test]
    fn accepts_stable_without_optional_governor() {
        let mut fields = healthy_fields();
        fields.remove("cpufreq_governor");
        assert!(validate(&fields).is_empty());
    }

    #[test]
    fn rejects_wrong_cpu_and_governor() {
        let mut fields = healthy_fields();
        fields.insert("cpu_count".to_string(), Value::String("2".to_string()));
        fields.insert(
            "cpufreq_governor".to_string(),
            Value::String("ondemand".to_string()),
        );
        let issues = validate(&fields);
        assert!(
            issues
                .iter()
                .any(|issue| issue.code == "unexpected_cpu_count")
        );
        assert!(
            issues
                .iter()
                .any(|issue| issue.code == "unexpected_governor")
        );
    }
}
