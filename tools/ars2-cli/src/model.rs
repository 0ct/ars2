use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};
use serde_json::Value;

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SampleRecord {
    pub sample: u64,
    pub local_time: f64,
    pub reachable: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub baseline_boot_id: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ssh_status: Option<i32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ssh_stderr: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub error: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub consecutive_failures: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub mode: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub requested_duration_seconds: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub requested_interval_seconds: Option<f64>,
    #[serde(flatten)]
    pub fields: BTreeMap<String, Value>,
}

impl SampleRecord {
    pub fn new(sample: u64, local_time: f64) -> Self {
        Self {
            sample,
            local_time,
            reachable: false,
            baseline_boot_id: None,
            ssh_status: None,
            ssh_stderr: None,
            error: None,
            consecutive_failures: None,
            mode: None,
            requested_duration_seconds: None,
            requested_interval_seconds: None,
            fields: BTreeMap::new(),
        }
    }

    pub fn metric(&self, name: &str) -> Option<String> {
        self.fields.get(name).and_then(|value| match value {
            Value::String(value) => Some(value.clone()),
            Value::Number(value) => Some(value.to_string()),
            _ => None,
        })
    }
}

#[derive(Clone, Debug, Eq, PartialEq, Serialize)]
pub struct Issue {
    pub code: String,
    pub message: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub sample: Option<u64>,
}

impl Issue {
    pub fn new(code: impl Into<String>, message: impl Into<String>) -> Self {
        Self {
            code: code.into(),
            message: message.into(),
            sample: None,
        }
    }

    pub fn at_sample(mut self, sample: u64) -> Self {
        self.sample = Some(sample);
        self
    }
}
