use std::{
    collections::BTreeMap,
    io::Write,
    path::PathBuf,
    process::{Command, Stdio},
    time::Duration,
};

use serde_json::Value;
use tempfile::TempDir;
use wait_timeout::ChildExt;

use crate::{
    cli::ConnectionArgs,
    error::{Error, Result},
};

pub const REMOTE_SCRIPT: &str = r##"printf 'boot_id=%s\n' "$(cat /proc/sys/kernel/random/boot_id)"
printf 'uptime_seconds=%s\n' "$(cut -d' ' -f1 /proc/uptime)"
printf 'cpu_count=%s\n' "$(ls -d /sys/devices/system/cpu/cpu[0-9]* | wc -l)"
printf 'cpu_online=%s\n' "$(cat /sys/devices/system/cpu/online)"
printf 'load=%s\n' "$(cut -d' ' -f1-3 /proc/loadavg)"
printf 'mem_available_kb=%s\n' "$(awk '/MemAvailable/{print $2}' /proc/meminfo)"
printf 'temperature_mc=%s\n' "$(cat /sys/class/thermal/thermal_zone0/temp)"
printf 'cpufreq_governor=%s\n' "$(cat /sys/devices/system/cpu/cpufreq/policy0/scaling_governor 2>/dev/null)"
printf 'scpu_hz=%s\n' "$(cat /sys/kernel/debug/clk/scpu/clk_rate)"
for d in /sys/class/regulator/regulator.*; do
 [ "$(cat "$d/name")" = cpudvs ] && printf 'cpudvs_uv=%s\n' "$(cat "$d/microvolts")"
done
for n in eth0 eth1; do
 printf '%s_rx_errors=%s\n' "$n" "$(cat /sys/class/net/$n/statistics/rx_errors)"
 printf '%s_tx_errors=%s\n' "$n" "$(cat /sys/class/net/$n/statistics/tx_errors)"
 printf '%s_rx_dropped=%s\n' "$n" "$(cat /sys/class/net/$n/statistics/rx_dropped)"
 printf '%s_tx_dropped=%s\n' "$n" "$(cat /sys/class/net/$n/statistics/tx_dropped)"
done
printf 'sata_crc=%s\n' "$(
 sata=
 for disk in /sys/block/sd*; do
  [ -f "$disk/device/model" ] || continue
  case "$(cat "$disk/device/model")" in *QW521*) sata=${disk##*/}; break;; esac
 done
 [ -n "$sata" ] && smartctl -a "/dev/$sata" | awk '$1 == 199 {print $10}'
)"
printf 'jellyfin_health=%s\n' "$(docker inspect -f '{{.State.Health.Status}}' jellyfin 2>/dev/null)"
printf 'critical_dmesg_count=%s\n' "$(dmesg | grep -ciE 'Kernel panic|BUG:|segfault|I/O error|controller timed out|wait pll ready timeout')""##;

#[derive(Debug, Eq, PartialEq)]
pub struct RemoteOutput {
    pub status: i32,
    pub stdout: String,
    pub stderr: String,
}

pub trait RemoteExecutor {
    fn execute(&mut self, command: &str, input: Option<&str>) -> Result<RemoteOutput>;
}

pub struct SshExecutor {
    host: String,
    key: PathBuf,
    connect_timeout: u64,
    command_timeout: Duration,
    _temporary_directory: TempDir,
    known_hosts: PathBuf,
}

impl SshExecutor {
    pub fn new(args: &ConnectionArgs) -> Result<Self> {
        if !args.key.is_file() {
            return Err(Error::Input(format!(
                "SSH private key does not exist: {}",
                args.key.display()
            )));
        }
        if args.connect_timeout == 0 || args.command_timeout == 0 {
            return Err(Error::Input(
                "SSH connect and command timeouts must be greater than zero".to_string(),
            ));
        }
        let temporary_directory = tempfile::tempdir()?;
        let known_hosts = temporary_directory.path().join("known_hosts");
        Ok(Self {
            host: args.host.clone(),
            key: args.key.clone(),
            connect_timeout: args.connect_timeout,
            command_timeout: Duration::from_secs(args.command_timeout),
            _temporary_directory: temporary_directory,
            known_hosts,
        })
    }
}

impl RemoteExecutor for SshExecutor {
    fn execute(&mut self, command: &str, input: Option<&str>) -> Result<RemoteOutput> {
        let mut child = Command::new("ssh")
            .args([
                "-o",
                "LogLevel=ERROR",
                "-o",
                "StrictHostKeyChecking=no",
                "-o",
                &format!("UserKnownHostsFile={}", self.known_hosts.display()),
                "-o",
                "BatchMode=yes",
                "-o",
                &format!("ConnectTimeout={}", self.connect_timeout),
                "-i",
            ])
            .arg(&self.key)
            .arg(format!("root@{}", self.host))
            .arg(command)
            .stdin(if input.is_some() {
                Stdio::piped()
            } else {
                Stdio::null()
            })
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .map_err(|error| Error::Input(format!("failed to start ssh: {error}")))?;

        if let Some(input) = input {
            let mut stdin = child
                .stdin
                .take()
                .ok_or_else(|| Error::Input("failed to open ssh standard input".to_string()))?;
            stdin.write_all(input.as_bytes())?;
            drop(stdin);
        }

        if child.wait_timeout(self.command_timeout)?.is_none() {
            child.kill()?;
            let _ = child.wait_with_output();
            return Err(Error::Validation(format!(
                "ssh command timed out after {} seconds",
                self.command_timeout.as_secs()
            )));
        }
        let output = child.wait_with_output()?;
        Ok(RemoteOutput {
            status: output.status.code().unwrap_or(-1),
            stdout: String::from_utf8_lossy(&output.stdout).into_owned(),
            stderr: String::from_utf8_lossy(&output.stderr).into_owned(),
        })
    }
}

pub fn collect(
    executor: &mut dyn RemoteExecutor,
    preflight_complete: &mut bool,
) -> Result<BTreeMap<String, Value>> {
    if !*preflight_complete {
        let preflight = executor.execute("sh -n", Some(REMOTE_SCRIPT))?;
        if preflight.status != 0 {
            return Err(Error::Validation(format!(
                "remote shell preflight failed: {}",
                preflight.stderr.trim()
            )));
        }
        *preflight_complete = true;
    }
    let output = executor.execute(REMOTE_SCRIPT, None)?;
    if output.status != 0 {
        return Err(Error::Validation(format!(
            "ssh exited {}: {}",
            output.status,
            output.stderr.trim()
        )));
    }
    let mut fields = BTreeMap::new();
    for line in output.stdout.lines() {
        if let Some((name, value)) = line.split_once('=') {
            fields.insert(name.to_string(), Value::String(value.to_string()));
        }
    }
    Ok(fields)
}

#[cfg(test)]
mod tests {
    use super::{REMOTE_SCRIPT, RemoteExecutor, RemoteOutput, collect};
    use crate::error::{Error, Result};

    struct FakeExecutor {
        output: RemoteOutput,
        preflight_status: i32,
        preflight_calls: usize,
    }

    impl RemoteExecutor for FakeExecutor {
        fn execute(&mut self, _command: &str, input: Option<&str>) -> Result<RemoteOutput> {
            if input.is_some() {
                self.preflight_calls += 1;
                return Ok(RemoteOutput {
                    status: self.preflight_status,
                    stdout: String::new(),
                    stderr: "bad shell".to_string(),
                });
            }
            Ok(RemoteOutput {
                status: self.output.status,
                stdout: self.output.stdout.clone(),
                stderr: self.output.stderr.clone(),
            })
        }
    }

    #[test]
    fn remote_script_has_closed_final_command_substitution() {
        assert!(REMOTE_SCRIPT.ends_with("')\""));
    }

    #[test]
    fn parses_key_value_output() {
        let mut executor = FakeExecutor {
            output: RemoteOutput {
                status: 0,
                stdout: "boot_id=abc\nscpu_hz=800000000\nignored\n".to_string(),
                stderr: String::new(),
            },
            preflight_status: 0,
            preflight_calls: 0,
        };
        let mut preflight_complete = false;
        let fields = collect(&mut executor, &mut preflight_complete).unwrap();
        let second = collect(&mut executor, &mut preflight_complete).unwrap();
        assert_eq!(fields["boot_id"], "abc");
        assert_eq!(fields["scpu_hz"], "800000000");
        assert_eq!(fields.len(), 2);
        assert_eq!(second, fields);
        assert_eq!(executor.preflight_calls, 1);
    }

    #[test]
    fn rejects_failed_preflight_and_ssh() {
        let mut preflight = FakeExecutor {
            output: RemoteOutput {
                status: 0,
                stdout: String::new(),
                stderr: String::new(),
            },
            preflight_status: 2,
            preflight_calls: 0,
        };
        assert!(matches!(
            collect(&mut preflight, &mut false),
            Err(Error::Validation(_))
        ));

        let mut ssh = FakeExecutor {
            output: RemoteOutput {
                status: 255,
                stdout: String::new(),
                stderr: "unreachable".to_string(),
            },
            preflight_status: 0,
            preflight_calls: 0,
        };
        assert!(matches!(
            collect(&mut ssh, &mut false),
            Err(Error::Validation(_))
        ));
    }
}
