use std::{
    collections::{BTreeMap, BTreeSet},
    fs::{self, File},
    io::Read,
    path::{Component, Path},
};

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

use crate::{
    Outcome, Result,
    cli::{OutputFormat, VerifyReleaseArgs},
    model::Issue,
};

const DEFAULT_IMAGE: &str = "ars2-sysupgrade.img";
const PUBLIC_KEY: &str = "ars2-sysupgrade-signing-public-key.pub";
const RESCUE_SCRIPT: &str = "ars2-rescue-flash.sh";
const MANIFEST: &str = "manifest.json";
const SUMS: &str = "SHA256SUMS";

#[derive(Debug, Deserialize)]
struct Manifest {
    schema: u64,
    sysupgrade: String,
    sysupgrade_size: u64,
    sysupgrade_sha256: String,
    #[serde(flatten)]
    extra: BTreeMap<String, serde_json::Value>,
}

#[derive(Debug, Serialize)]
pub struct VerifiedFile {
    pub name: String,
    pub size: u64,
    pub sha256: String,
}

#[derive(Debug, Serialize)]
pub struct ReleaseReport {
    pub schema: u32,
    pub status: String,
    pub tag: Option<String>,
    pub run_id: Option<u64>,
    pub files: Vec<VerifiedFile>,
    pub issues: Vec<Issue>,
}

impl ReleaseReport {
    pub fn outcome(&self) -> Outcome {
        if self.status == "PASS" {
            Outcome::Pass
        } else {
            Outcome::Fail
        }
    }
}

fn safe_file_name(name: &str) -> bool {
    !name.is_empty()
        && !name.contains(['/', '\\'])
        && Path::new(name).components().count() == 1
        && matches!(
            Path::new(name).components().next(),
            Some(Component::Normal(_))
        )
}

fn valid_sha256(value: &str) -> bool {
    value.len() == 64 && value.bytes().all(|byte| byte.is_ascii_hexdigit())
}

fn hash_file(path: &Path) -> std::io::Result<(u64, String)> {
    let mut file = File::open(path)?;
    let mut hasher = Sha256::new();
    let mut buffer = [0_u8; 64 * 1024];
    let mut size = 0_u64;
    loop {
        let count = file.read(&mut buffer)?;
        if count == 0 {
            break;
        }
        hasher.update(&buffer[..count]);
        size = size.saturating_add(count as u64);
    }
    Ok((size, format!("{:x}", hasher.finalize())))
}

fn parse_sums(content: &str) -> (BTreeMap<String, String>, Vec<Issue>) {
    let mut entries = BTreeMap::new();
    let mut issues = Vec::new();
    for (index, line) in content.lines().enumerate() {
        let line_number = index + 1;
        if line.trim().is_empty() {
            continue;
        }
        let bytes = line.as_bytes();
        if bytes.len() < 67 || !bytes[..64].iter().all(u8::is_ascii_hexdigit) {
            issues.push(Issue::new(
                "invalid_checksum_line",
                format!("SHA256SUMS:{line_number} is not a valid SHA-256 entry"),
            ));
            continue;
        }
        let separator = &bytes[64..66];
        if separator != b"  " && separator != b" *" {
            issues.push(Issue::new(
                "invalid_checksum_line",
                format!("SHA256SUMS:{line_number} has an invalid separator"),
            ));
            continue;
        }
        let name = &line[66..];
        if !safe_file_name(name) {
            issues.push(Issue::new(
                "unsafe_file_name",
                format!("SHA256SUMS:{line_number} contains unsafe file name {name:?}"),
            ));
            continue;
        }
        let hash = line[..64].to_ascii_lowercase();
        if entries.insert(name.to_string(), hash).is_some() {
            issues.push(Issue::new(
                "duplicate_checksum_entry",
                format!("SHA256SUMS contains duplicate entries for {name}"),
            ));
        }
    }
    (entries, issues)
}

fn load_manifest(directory: &Path) -> (Option<Manifest>, Vec<Issue>) {
    let path = directory.join(MANIFEST);
    let mut issues = Vec::new();
    let manifest = match fs::read(&path) {
        Ok(bytes) => match serde_json::from_slice::<Manifest>(&bytes) {
            Ok(manifest) => Some(manifest),
            Err(error) => {
                issues.push(Issue::new(
                    "invalid_manifest",
                    format!("manifest.json is invalid: {error}"),
                ));
                None
            }
        },
        Err(error) => {
            issues.push(Issue::new(
                "missing_file",
                format!("cannot read manifest.json: {error}"),
            ));
            None
        }
    };
    if let Some(manifest) = &manifest {
        if manifest.schema != 1 {
            issues.push(Issue::new(
                "unsupported_manifest_schema",
                format!("expected manifest schema 1, found {}", manifest.schema),
            ));
        }
        if !safe_file_name(&manifest.sysupgrade) {
            issues.push(Issue::new(
                "unsafe_file_name",
                format!(
                    "manifest sysupgrade name is unsafe: {:?}",
                    manifest.sysupgrade
                ),
            ));
        }
        if !valid_sha256(&manifest.sysupgrade_sha256) {
            issues.push(Issue::new(
                "invalid_manifest_hash",
                "manifest sysupgrade_sha256 must contain 64 hexadecimal characters",
            ));
        }
        if manifest.sysupgrade_size == 0 {
            issues.push(Issue::new(
                "invalid_manifest_size",
                "manifest sysupgrade_size must be greater than zero",
            ));
        }
    }
    (manifest, issues)
}

pub fn verify(directory: &Path) -> ReleaseReport {
    let mut issues = Vec::new();
    let (manifest, manifest_issues) = load_manifest(directory);
    issues.extend(manifest_issues);
    let (sums, sums_issues) = match fs::read_to_string(directory.join(SUMS)) {
        Ok(content) => parse_sums(&content),
        Err(error) => (
            BTreeMap::new(),
            vec![Issue::new(
                "missing_file",
                format!("cannot read SHA256SUMS: {error}"),
            )],
        ),
    };
    issues.extend(sums_issues);

    let image_name = manifest
        .as_ref()
        .map(|manifest| manifest.sysupgrade.as_str())
        .filter(|name| safe_file_name(name))
        .unwrap_or(DEFAULT_IMAGE);
    let required = [MANIFEST, SUMS, image_name, PUBLIC_KEY, RESCUE_SCRIPT];
    let names = required
        .iter()
        .map(|name| name.to_string())
        .chain(sums.keys().cloned())
        .collect::<BTreeSet<_>>();
    let mut actual = BTreeMap::new();
    let mut files = Vec::new();
    for name in names {
        match hash_file(&directory.join(&name)) {
            Ok((size, sha256)) => {
                actual.insert(name.clone(), (size, sha256.clone()));
                files.push(VerifiedFile { name, size, sha256 });
            }
            Err(error) => issues.push(Issue::new(
                "missing_file",
                format!("cannot read {name}: {error}"),
            )),
        }
    }

    for name in required {
        if name == SUMS {
            continue;
        }
        if !sums.contains_key(name) {
            issues.push(Issue::new(
                "missing_checksum_entry",
                format!("SHA256SUMS has no entry for {name}"),
            ));
        }
        if let Some((size, _)) = actual.get(name)
            && *size == 0
        {
            issues.push(Issue::new(
                "empty_file",
                format!("required release asset {name} is empty"),
            ));
        }
    }
    for (name, expected) in &sums {
        if let Some((_, actual_hash)) = actual.get(name)
            && actual_hash != expected
        {
            issues.push(Issue::new(
                "hash_mismatch",
                format!("{name}: expected {expected}, found {actual_hash}"),
            ));
        }
    }
    if let Some(manifest) = &manifest
        && let Some((size, hash)) = actual.get(image_name)
    {
        if *size != manifest.sysupgrade_size {
            issues.push(Issue::new(
                "size_mismatch",
                format!(
                    "{image_name}: manifest expects {} bytes, found {size}",
                    manifest.sysupgrade_size
                ),
            ));
        }
        if !hash.eq_ignore_ascii_case(&manifest.sysupgrade_sha256) {
            issues.push(Issue::new(
                "manifest_hash_mismatch",
                format!(
                    "{image_name}: manifest expects {}, found {hash}",
                    manifest.sysupgrade_sha256
                ),
            ));
        }
    }

    ReleaseReport {
        schema: 1,
        status: if issues.is_empty() { "PASS" } else { "FAIL" }.to_string(),
        tag: manifest.as_ref().and_then(|manifest| {
            manifest
                .extra
                .get("tag")
                .and_then(serde_json::Value::as_str)
                .map(str::to_string)
        }),
        run_id: manifest.as_ref().and_then(|manifest| {
            manifest
                .extra
                .get("run_id")
                .and_then(serde_json::Value::as_u64)
        }),
        files,
        issues,
    }
}

fn human_report(report: &ReleaseReport) -> String {
    let mut output = format!("Status: {}\n", report.status);
    if let Some(tag) = &report.tag {
        output.push_str(&format!("Tag: {tag}\n"));
    }
    if let Some(run_id) = report.run_id {
        output.push_str(&format!("Run ID: {run_id}\n"));
    }
    for file in &report.files {
        output.push_str(&format!("{}  {}  {}\n", file.sha256, file.size, file.name));
    }
    for issue in &report.issues {
        output.push_str(&format!("{}: {}\n", issue.code, issue.message));
    }
    output
}

pub fn run(args: &VerifyReleaseArgs) -> Result<Outcome> {
    let report = verify(&args.directory);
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
    use std::{fs, path::Path};

    use serde_json::{Value, json};
    use tempfile::tempdir;

    use super::{PUBLIC_KEY, RESCUE_SCRIPT, hash_file, parse_sums, safe_file_name, verify};
    use crate::Outcome;

    fn make_release(directory: &Path) {
        let image = directory.join("ars2-sysupgrade.img");
        fs::write(&image, b"firmware").unwrap();
        fs::write(directory.join(PUBLIC_KEY), b"public-key").unwrap();
        fs::write(directory.join(RESCUE_SCRIPT), b"rescue").unwrap();
        let (_, image_hash) = hash_file(&image).unwrap();
        let manifest = json!({
            "schema": 1,
            "tag": "v1",
            "run_id": 42,
            "sysupgrade": "ars2-sysupgrade.img",
            "sysupgrade_size": 8,
            "sysupgrade_sha256": image_hash,
        });
        fs::write(
            directory.join("manifest.json"),
            serde_json::to_vec_pretty(&manifest).unwrap(),
        )
        .unwrap();
        let mut sums = String::new();
        for name in [
            "ars2-sysupgrade.img",
            "manifest.json",
            PUBLIC_KEY,
            RESCUE_SCRIPT,
        ] {
            let (_, hash) = hash_file(&directory.join(name)).unwrap();
            sums.push_str(&format!("{hash}  {name}\n"));
        }
        fs::write(directory.join("SHA256SUMS"), sums).unwrap();
    }

    #[test]
    fn accepts_valid_release() {
        let directory = tempdir().unwrap();
        make_release(directory.path());
        let report = verify(directory.path());
        assert_eq!(report.outcome(), Outcome::Pass);
        assert_eq!(report.tag.as_deref(), Some("v1"));
        assert_eq!(report.run_id, Some(42));
        assert_eq!(report.files.len(), 5);
    }

    #[test]
    fn rejects_wrong_hash_and_size() {
        let directory = tempdir().unwrap();
        make_release(directory.path());
        fs::write(directory.path().join("ars2-sysupgrade.img"), b"changed").unwrap();
        let report = verify(directory.path());
        assert_eq!(report.outcome(), Outcome::Fail);
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "hash_mismatch")
        );
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "size_mismatch")
        );
    }

    #[test]
    fn rejects_missing_asset() {
        let directory = tempdir().unwrap();
        make_release(directory.path());
        fs::remove_file(directory.path().join(RESCUE_SCRIPT)).unwrap();
        let report = verify(directory.path());
        assert_eq!(report.outcome(), Outcome::Fail);
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "missing_file")
        );
    }

    #[test]
    fn rejects_duplicate_and_unsafe_checksum_entries() {
        let directory = tempdir().unwrap();
        make_release(directory.path());
        let sums = fs::read_to_string(directory.path().join("SHA256SUMS")).unwrap();
        let duplicate = sums.lines().next().unwrap();
        fs::write(
            directory.path().join("SHA256SUMS"),
            format!("{sums}{duplicate}\n{}  ../escape\n", "0".repeat(64)),
        )
        .unwrap();
        let report = verify(directory.path());
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "duplicate_checksum_entry")
        );
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "unsafe_file_name")
        );
    }

    #[test]
    fn checksum_names_must_be_plain_relative_files() {
        for name in [
            "",
            ".",
            "..",
            "../escape",
            "..\\escape",
            "/absolute",
            "dir/file",
            "dir\\file",
            "C:\\image",
        ] {
            assert!(!safe_file_name(name), "name={name:?}");
        }
        let (entries, issues) = parse_sums(&format!("{}  image.bin\n", "0".repeat(64)));
        assert!(issues.is_empty());
        assert!(entries.contains_key("image.bin"));
    }

    #[test]
    fn rejects_invalid_manifest() {
        let directory = tempdir().unwrap();
        make_release(directory.path());
        let path = directory.path().join("manifest.json");
        let mut manifest: Value = serde_json::from_slice(&fs::read(&path).unwrap()).unwrap();
        manifest["sysupgrade_size"] = Value::from(9);
        fs::write(&path, serde_json::to_vec(&manifest).unwrap()).unwrap();
        let report = verify(directory.path());
        assert_eq!(report.outcome(), Outcome::Fail);
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "size_mismatch")
        );
        assert!(
            report
                .issues
                .iter()
                .any(|issue| issue.code == "hash_mismatch")
        );
    }
}
