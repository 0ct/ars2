import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/build_provenance.py"


class BuildProvenanceTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "root"
        self.output = self.root / "output"
        self.context = self.output / "ars2-validation-context"
        self.kernel_directory = self.context / "kernel"
        self.kernel_directory.mkdir(parents=True)
        self.inputs = {
            "upstream.lock": {"schema": 1, "source": {"commit": "a" * 40}},
            "components.json": {"schema": 1, "components": []},
            "feed-install.json": {"schema": 1, "selected": []},
        }
        for name, value in self.inputs.items():
            (self.root / name).write_text(json.dumps(value), encoding="utf-8")
        (self.root / ".gitignore").write_text("output/\n", encoding="utf-8")
        self.image = self.output / "ars2-sysupgrade.img"
        self.image.write_bytes(b"signed firmware\n")
        self.rootfs_manifest = self.output / "ars2-rootfs-files.txt"
        self.rootfs_manifest.write_text("squashfs-root\nsquashfs-root/usr\n", encoding="utf-8")
        self.public_key = self.context / "key-build.pub"
        self.public_key.write_bytes(b"untrusted comment: test public key\n")
        self.kernel = self.kernel_directory / "kernel-6.12.111~0123abcdef-r1.apk"
        self.kernel.write_bytes(b"kernel package\n")
        self.provenance = self.output / "ars2-build-provenance.json"
        self.git("init", "-q")
        self.git("add", ".")
        self.git(
            "-c",
            "user.name=ARS2 Test",
            "-c",
            "user.email=ars2@example.invalid",
            "commit",
            "-q",
            "-m",
            "test inputs",
        )

    def git(self, *arguments):
        return subprocess.run(
            ["git", "-C", str(self.root), *arguments],
            check=True,
            capture_output=True,
            text=True,
        )

    def run_script(self, root=None, output=None):
        command = [sys.executable, str(SCRIPT), "--root", str(root or self.root)]
        if output is not None:
            command.extend(["--output", str(output)])
        return subprocess.run(command, capture_output=True)

    def test_fields_are_derived_from_actual_inputs(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(self.provenance.read_bytes())
        self.assertEqual(
            set(report),
            {
                "schema",
                "ars2",
                "inputs",
                "kernel",
                "firmware",
                "rootfs_manifest",
                "signing_public_key",
            },
        )
        self.assertEqual(report["schema"], 1)
        self.assertEqual(
            report["ars2"],
            {"commit": self.git("rev-parse", "HEAD").stdout.strip(), "dirty": False},
        )
        self.assertEqual(
            report["inputs"],
            {
                name: hashlib.sha256((self.root / name).read_bytes()).hexdigest()
                for name in self.inputs
            },
        )
        self.assertEqual(report["kernel"], {"release": "6.12.111", "vermagic": "0123abcdef"})
        self.assertEqual(
            report["firmware"],
            {
                "filename": self.image.name,
                "size": self.image.stat().st_size,
                "sha256": hashlib.sha256(self.image.read_bytes()).hexdigest(),
            },
        )
        self.assertEqual(
            report["rootfs_manifest"],
            {"sha256": hashlib.sha256(self.rootfs_manifest.read_bytes()).hexdigest()},
        )
        self.assertEqual(
            report["signing_public_key"],
            {"sha256": hashlib.sha256(self.public_key.read_bytes()).hexdigest()},
        )

    def test_repeated_generation_is_byte_identical(self):
        first = self.run_script()
        first_bytes = self.provenance.read_bytes()
        second = self.run_script()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(self.provenance.read_bytes(), first_bytes)

    def test_every_required_file_is_enforced(self):
        paths = [
            *(self.root / name for name in self.inputs),
            self.image,
            self.rootfs_manifest,
            self.public_key,
            self.kernel,
        ]
        for path in paths:
            with self.subTest(path=path.relative_to(self.root).as_posix()):
                original = path.read_bytes()
                path.unlink()
                result = self.run_script()
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.provenance.exists())
                path.write_bytes(original)

    def test_invalid_json_inputs_fail(self):
        for name in self.inputs:
            with self.subTest(input=name):
                path = self.root / name
                original = path.read_bytes()
                path.write_bytes(b"{not json\n")
                result = self.run_script()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"invalid JSON", result.stderr)
                self.assertFalse(self.provenance.exists())
                path.write_bytes(original)

    def test_zero_length_firmware_fails(self):
        self.image.write_bytes(b"")
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"firmware image is empty", result.stderr)
        self.assertFalse(self.provenance.exists())

    def test_input_change_updates_its_hash(self):
        first = self.run_script()
        self.assertEqual(first.returncode, 0, first.stderr)
        original = json.loads(self.provenance.read_bytes())
        (self.root / "upstream.lock").write_text(
            json.dumps({"schema": 1, "source": {"commit": "b" * 40}}),
            encoding="utf-8",
        )
        second = self.run_script()
        self.assertEqual(second.returncode, 0, second.stderr)
        changed = json.loads(self.provenance.read_bytes())
        self.assertNotEqual(changed["inputs"]["upstream.lock"], original["inputs"]["upstream.lock"])
        self.assertEqual(changed["inputs"]["components.json"], original["inputs"]["components.json"])
        self.assertEqual(changed["firmware"], original["firmware"])

    def test_firmware_change_updates_its_hash(self):
        first = self.run_script()
        self.assertEqual(first.returncode, 0, first.stderr)
        original = json.loads(self.provenance.read_bytes())
        image_bytes = self.image.read_bytes()
        self.image.write_bytes(image_bytes[:-1] + bytes([image_bytes[-1] ^ 1]))
        second = self.run_script()
        self.assertEqual(second.returncode, 0, second.stderr)
        changed = json.loads(self.provenance.read_bytes())
        self.assertEqual(changed["firmware"]["size"], original["firmware"]["size"])
        self.assertEqual(
            changed["firmware"]["sha256"],
            hashlib.sha256(self.image.read_bytes()).hexdigest(),
        )
        self.assertNotEqual(changed["firmware"]["sha256"], original["firmware"]["sha256"])
        for field in original:
            if field != "firmware":
                self.assertEqual(changed[field], original[field])

    def test_bad_paths_fail_without_overwriting_inputs(self):
        missing = self.run_script(root=Path(self.temporary.name) / "missing")
        self.assertNotEqual(missing.returncode, 0)

        directory = self.run_script(output=self.output)
        self.assertNotEqual(directory.returncode, 0)
        self.assertIn(b"cannot write provenance output", directory.stderr)

        input_path = self.root / "upstream.lock"
        original = input_path.read_bytes()
        overwrite = self.run_script(output=input_path)
        self.assertNotEqual(overwrite.returncode, 0)
        self.assertEqual(input_path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
