import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "validate_install_acceptance", ROOT / "scripts/validate_install_acceptance.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class InstallAcceptanceTest(unittest.TestCase):
    def write_record(self, directory, document):
        path = Path(directory) / "acceptance.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        return path

    def passed_record(self, evidence):
        return {
            "schema": 1,
            "paths": {
                name: {"status": "PASS", "evidence": evidence, "sha256": "0" * 64}
                for name in ("istore", "run-script", "apk-install-upgrade")
            },
        }

    def test_current_acceptance_record_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "status is not PASS"):
            MODULE.validate_acceptance()

    def test_malformed_root_and_boolean_schema_fail_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "acceptance.json"
            path.write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "must be an object"):
                MODULE.validate_acceptance(path)
            path.write_text('{"schema": true}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "schema must be 1"):
                MODULE.validate_acceptance(path)

    def test_all_paths_require_existing_repository_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            evidence = root / "evidence.txt"
            evidence.write_text("verified", encoding="utf-8")
            record = self.write_record(root, self.passed_record(str(evidence)))
            with self.assertRaisesRegex(ValueError, "must be inside the repository"):
                MODULE.validate_acceptance(record)

    def test_missing_evidence_blocks_pass_status(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            record_data = self.passed_record("missing.txt")
            record = self.write_record(root, record_data)
            with self.assertRaisesRegex(ValueError, "evidence file does not exist"):
                MODULE.validate_acceptance(record)

    def test_evidence_hash_mismatch_blocks_acceptance(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            evidence = root / "evidence.txt"
            evidence.write_text("actual report", encoding="utf-8")
            record_data = self.passed_record("")
            for name in ("istore", "run-script", "apk-install-upgrade"):
                record_data["paths"][name]["evidence"] = evidence.name
                record_data["paths"][name]["sha256"] = "0" * 64
            record = self.write_record(root, record_data)
            module_root = MODULE.ROOT
            MODULE.ROOT = root
            try:
                with self.assertRaisesRegex(ValueError, "evidence SHA-256 mismatch"):
                    MODULE.validate_acceptance(record)
            finally:
                MODULE.ROOT = module_root

    def test_missing_evidence_hash_blocks_acceptance(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            evidence = root / "evidence.txt"
            evidence.write_text("actual report", encoding="utf-8")
            record_data = self.passed_record(evidence.name)
            for name in ("istore", "run-script", "apk-install-upgrade"):
                record_data["paths"][name]["sha256"] = ""
            record = self.write_record(root, record_data)
            module_root = MODULE.ROOT
            MODULE.ROOT = root
            try:
                with self.assertRaisesRegex(ValueError, "SHA-256 is missing or invalid"):
                    MODULE.validate_acceptance(record)
            finally:
                MODULE.ROOT = module_root

    def test_empty_evidence_file_does_not_count_as_acceptance(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in ("istore", "run-script", "apk-install-upgrade"):
                (root / f"{name}.txt").write_text("", encoding="utf-8")
            record_data = self.passed_record("")
            for name in ("istore", "run-script", "apk-install-upgrade"):
                record_data["paths"][name]["evidence"] = f"{name}.txt"
            record = self.write_record(root, record_data)
            module_root = MODULE.ROOT
            MODULE.ROOT = root
            try:
                with self.assertRaisesRegex(ValueError, "evidence file is empty"):
                    MODULE.validate_acceptance(record)
            finally:
                MODULE.ROOT = module_root

    def test_only_all_paths_with_in_repo_evidence_pass(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            files = []
            for name in ("istore", "run-script", "apk-install-upgrade"):
                evidence = root / f"{name}.txt"
                evidence.write_text("verified", encoding="utf-8")
                files.append(evidence)
            record_data = self.passed_record("")
            for name, evidence in zip(
                ("istore", "run-script", "apk-install-upgrade"), files
            ):
                record_data["paths"][name]["evidence"] = evidence.name
                record_data["paths"][name]["sha256"] = hashlib.sha256(
                    evidence.read_bytes()
                ).hexdigest()
            record = self.write_record(root, record_data)
            module_root = MODULE.ROOT
            MODULE.ROOT = root
            try:
                self.assertTrue(MODULE.validate_acceptance(record))
            finally:
                MODULE.ROOT = module_root

    def test_build_and_ci_gate_precedes_source_or_cache_build(self):
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        workflow = (ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8")
        prepare = makefile.split("prepare:\n", 1)[1].split("\nbuild:", 1)[0]
        jobs = workflow.split("\njobs:\n", 1)[1].split("\n  release:\n", 1)[0]
        gate_job = jobs.split("\n  static:\n", 1)[0]
        static_job = jobs.split("\n  static:\n", 1)[1].split("\n  cli:\n", 1)[0]
        cli_job = jobs.split("\n  cli:\n", 1)[1].split("\n  build:\n", 1)[0]
        build_job = jobs.split("\n  build:\n", 1)[1]
        self.assertIn("install-acceptance:", gate_job)
        self.assertIn("validate_install_acceptance.py", gate_job)
        for job_name, job in (
            ("static", static_job),
            ("cli", cli_job),
            ("build", build_job),
        ):
            self.assertIn("needs: install-acceptance", job, job_name)
        release_job = workflow.split("\n  release:\n", 1)[1]
        self.assertIn("needs: [static, cli, build]", release_job)
        self.assertNotIn("Verify plugin installation acceptance", build_job)
        self.assertLess(
            prepare.index("validate_install_acceptance.py"),
            prepare.index("prepare_upstream.py"),
        )
        self.assertLess(
            build_job.index("needs: install-acceptance"),
            build_job.index("Restore validated firmware"),
        )


if __name__ == "__main__":
    unittest.main()
