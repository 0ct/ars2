import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "scripts-mac/gen_flash_combined.py"
UPGRADE_LIB = ROOT / "istoreos-tree/target/linux/armsr/base-files/lib/upgrade/ars2.sh"
P1_SIZE = 134209536
KERNEL_SECTOR = 69632
DTB_SECTOR = 13185
TABLE_SECTOR = 12544


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sparse_file(path, size, prefix):
    with path.open("wb") as handle:
        handle.write(prefix)
        handle.truncate(size)


def file_region(path, sector, size):
    with path.open("rb") as handle:
        handle.seek(sector * 512)
        return handle.read(size)


def shell_path(path):
    value = path.resolve().as_posix()
    if len(value) > 2 and value[1] == ":":
        return f"/{value[0].lower()}{value[2:]}"
    return value


class LocalRecoveryTest(unittest.TestCase):
    def make_rescue(self, root):
        script_dir = root / "scripts-mac"
        work = root / "work"
        output = work / "output"
        staging = root / "staging"
        script_dir.mkdir()
        output.mkdir(parents=True)
        staging.mkdir()
        generator = script_dir / GENERATOR.name
        shutil.copyfile(GENERATOR, generator)

        kernel = bytearray(512)
        kernel[8:16] = (0x280000).to_bytes(8, "little")
        kernel[56:60] = b"ARM\x64"
        dtb = bytes.fromhex("d00dfeed").ljust(512, b"\0")
        table = bytearray(512)
        table[:8] = b"VERONA__"
        table[186:194] = (0x2200000).to_bytes(8, "little")
        table[194:198] = len(kernel).to_bytes(4, "little")
        table[198:202] = len(kernel).to_bytes(4, "little")
        table[202:234] = hashlib.sha256(kernel).digest()
        table[314:322] = (0x670200).to_bytes(8, "little")
        table[322:326] = len(dtb).to_bytes(4, "little")
        table[330:362] = hashlib.sha256(dtb).digest()
        table[8:12] = (sum(table[12:496]) & 0xFFFFFFFF).to_bytes(4, "little")
        p1 = root / "target-p1"
        sparse_file(p1, P1_SIZE, b"hsqs")
        payloads = {
            "ars2-25.12-kernel-retry-hdrfix.bin": bytes(kernel),
            "ars2-dtb-retry.pad.bin": dtb,
            "ars2-fwtable-retry.bin": bytes(table),
        }
        for name, data in payloads.items():
            (output / name).write_bytes(data)
        shutil.copyfile(p1, output / "ars2-p1-retry.pad.img")

        old_table = b"old table".ljust(512, b"\0")
        old_p1 = root / "old-p1"
        sparse_file(old_p1, P1_SIZE, b"old p1")
        environment = os.environ.copy()
        environment["ARS2_WORK"] = str(work)
        elsewhere = root / "elsewhere"
        elsewhere.mkdir()
        command = [
            sys.executable,
            str(generator),
            "retry",
            sha256(old_table),
            file_hash(old_p1),
        ]
        subprocess.run(command, cwd=elsewhere, env=environment, check=True, capture_output=True)
        script = script_dir / "flash_retry.sh"
        first_output = script.read_bytes()
        subprocess.run(command, cwd=elsewhere, env=environment, check=True, capture_output=True)
        self.assertEqual(script.read_bytes(), first_output)
        self.assertFalse((elsewhere / "flash_retry.sh").exists())

        for source, target in (
            (output / "ars2-25.12-kernel-retry-hdrfix.bin", staging / "k-retry.bin"),
            (output / "ars2-dtb-retry.pad.bin", staging / "d-retry.bin"),
            (output / "ars2-fwtable-retry.bin", staging / "t-retry.bin"),
            (p1, staging / "p1-retry.bin"),
        ):
            shutil.copyfile(source, target)
        disk = root / "emmc"
        sparse_file(disk, KERNEL_SECTOR * 512 + len(kernel), b"")
        old_kernel = b"old kernel".ljust(len(kernel), b"\0")
        old_dtb = b"old dtb".ljust(len(dtb), b"\0")
        with disk.open("r+b") as handle:
            handle.seek(KERNEL_SECTOR * 512)
            handle.write(old_kernel)
            handle.seek(DTB_SECTOR * 512)
            handle.write(old_dtb)
            handle.seek(TABLE_SECTOR * 512)
            handle.write(old_table)
        current_p1 = root / "current-p1"
        shutil.copyfile(old_p1, current_p1)

        localized = script.read_text(encoding="utf-8")
        localized = localized.replace("/dev/mmcblk0p1", shell_path(current_p1))
        localized = localized.replace("/dev/mmcblk0", shell_path(disk))
        localized = localized.replace("/tmp/", shell_path(staging) + "/")
        self.assertNotIn("/dev/mmcblk0", localized)
        self.assertNotIn('"/tmp/', localized)
        local_script = root / "flash-local.sh"
        local_script.write_text(localized, encoding="utf-8", newline="\n")

        fake_bin = root / "bin"
        fake_bin.mkdir()
        real_dd = shutil.which("dd")
        self.assertIsNotNone(real_dd)
        dd = fake_bin / "dd"
        dd.write_text(
            """#!/bin/sh
input=
output=
seek=0
target=
for arg in "$@"; do
    case "$arg" in
        if=*) input=${arg#if=} ;;
        of=*) output=${arg#of=} ;;
        seek=*) seek=${arg#seek=} ;;
    esac
done
case "$input" in
    "$ARS2_TEST_KERNEL") target=kernel ;;
    "$ARS2_TEST_DTB") target=dtb ;;
    "$ARS2_TEST_TABLE") target=table ;;
    "$ARS2_TEST_P1") target=p1 ;;
esac
if [ "$target" = "${ARS2_FAIL_WRITE:-}" ] && [ -n "$target" ]; then
    "$REAL_DD" if="$input" of="$output" bs=1 count=1 seek="$((seek * 512))" conv=notrunc 2>&1
    exit 74
fi
exec "$REAL_DD" "$@"
""",
            encoding="utf-8",
            newline="\n",
        )
        dd.chmod(0o755)
        environment["PATH"] = str(fake_bin) + os.pathsep + environment.get("PATH", "")
        environment["REAL_DD"] = real_dd
        environment["ARS2_TEST_KERNEL"] = shell_path(staging / "k-retry.bin")
        environment["ARS2_TEST_DTB"] = shell_path(staging / "d-retry.bin")
        environment["ARS2_TEST_TABLE"] = shell_path(staging / "t-retry.bin")
        environment["ARS2_TEST_P1"] = shell_path(staging / "p1-retry.bin")
        return {
            "script": local_script,
            "generated_script": script,
            "generator_command": command,
            "generator_cwd": elsewhere,
            "output": output,
            "environment": environment,
            "disk": disk,
            "p1": current_p1,
            "old_table": old_table,
            "old_kernel": old_kernel,
            "old_dtb": old_dtb,
            "old_p1_hash": file_hash(old_p1),
            "target_p1_hash": file_hash(p1),
            "target_kernel": bytes(kernel),
            "target_dtb": dtb,
            "target_table": bytes(table),
        }

    def run_rescue(self, fixture, fail_write=None):
        environment = fixture["environment"].copy()
        environment["ARS2_FAIL_WRITE"] = fail_write or ""
        return subprocess.run(
            ["sh", str(fixture["script"])],
            env=environment,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def read_table(self, disk):
        return file_region(disk, TABLE_SECTOR, 512)

    def payload_hashes(self, fixture):
        return {
            "kernel": sha256(file_region(fixture["disk"], KERNEL_SECTOR, len(fixture["target_kernel"]))),
            "dtb": sha256(file_region(fixture["disk"], DTB_SECTOR, len(fixture["target_dtb"]))),
            "table": sha256(self.read_table(fixture["disk"])),
            "p1": file_hash(fixture["p1"]),
        }

    def assert_target_payloads(self, fixture):
        self.assertEqual(
            self.payload_hashes(fixture),
            {
                "kernel": sha256(fixture["target_kernel"]),
                "dtb": sha256(fixture["target_dtb"]),
                "table": sha256(fixture["target_table"]),
                "p1": fixture["target_p1_hash"],
            },
        )

    def test_partial_kernel_dtb_table_retry_and_repeat_converge(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            root = Path(temporary)
            for target in ("kernel", "dtb", "table"):
                with self.subTest(target=target):
                    case = root / target
                    case.mkdir()
                    fixture = self.make_rescue(case)
                    first = self.run_rescue(fixture, fail_write=target)
                    self.assertEqual(first.returncode, 74, first.stdout + first.stderr)
                    expected_bad = bytearray(fixture["target_table"])
                    expected_bad[0] = 0
                    expected_table = bytes(expected_bad)
                    if target == "table":
                        expected_table = fixture["target_table"][:1] + expected_table[1:]
                    else:
                        self.assertEqual(
                            file_region(
                                fixture["disk"],
                                KERNEL_SECTOR if target == "kernel" else DTB_SECTOR,
                                len(fixture["target_" + target]),
                            ),
                            fixture["target_" + target][:1] + fixture["old_" + target][1:],
                            first.stdout + first.stderr,
                        )
                    self.assertEqual(
                        self.read_table(fixture["disk"]), expected_table, first.stdout + first.stderr
                    )

                    second = self.run_rescue(fixture)
                    self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
                    self.assertIn("WRITE_OK", second.stdout)
                    third = self.run_rescue(fixture)
                    self.assertEqual(third.returncode, 0, third.stdout + third.stderr)
                    self.assertIn("WRITE_OK", third.stdout)
                    self.assert_target_payloads(fixture)

    def test_partial_p1_retry_and_repeat_converge(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            fixture = self.make_rescue(Path(temporary))
            first = self.run_rescue(fixture, fail_write="p1")
            self.assertEqual(first.returncode, 74, first.stdout + first.stderr)
            interrupted_table = self.read_table(fixture["disk"])
            self.assertNotEqual(file_hash(fixture["p1"]), fixture["old_p1_hash"])
            self.assertNotEqual(file_hash(fixture["p1"]), fixture["target_p1_hash"])

            second = self.run_rescue(fixture)
            expected_bad = bytearray(fixture["target_table"])
            expected_bad[0] = 0
            self.assertEqual(interrupted_table, bytes(expected_bad), second.stdout + second.stderr)
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertIn("WRITE_OK", second.stdout)
            third = self.run_rescue(fixture)
            self.assertEqual(third.returncode, 0, third.stdout + third.stderr)
            self.assertIn("WRITE_OK", third.stdout)
            self.assertEqual(self.read_table(fixture["disk"]), fixture["target_table"])
            self.assertEqual(file_hash(fixture["p1"]), fixture["target_p1_hash"])

            with fixture["disk"].open("r+b") as handle:
                handle.seek(TABLE_SECTOR * 512)
                handle.write(fixture["old_table"])
            with fixture["p1"].open("r+b") as handle:
                handle.write(b"X")
            disk_before = file_hash(fixture["disk"])
            p1_before = file_hash(fixture["p1"])
            rejected = self.run_rescue(fixture)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("ABORT: unknown p1 content", rejected.stdout + rejected.stderr)
            self.assertEqual(file_hash(fixture["disk"]), disk_before)
            self.assertEqual(file_hash(fixture["p1"]), p1_before)

    def test_missing_p1_preserves_existing_generated_script(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            fixture = self.make_rescue(Path(temporary))
            (fixture["output"] / "ars2-p1-retry.pad.img").unlink()
            before = fixture["generated_script"].read_bytes()
            result = subprocess.run(
                fixture["generator_command"],
                cwd=fixture["generator_cwd"],
                env=fixture["environment"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(fixture["generated_script"].read_bytes(), before)


class CertificateTimePreflightTest(unittest.TestCase):
    def run_preflight(self, root, dump, now):
        dump_path = root / "ucert.dump"
        dump_path.write_text(dump, encoding="utf-8")
        log = root / "calls"
        environment = os.environ.copy()
        environment.update(
            ARS2_UPGRADE_LIB=shell_path(UPGRADE_LIB),
            ARS2_CERT_DUMP=shell_path(dump_path),
            ARS2_TEST_LOG=shell_path(log),
            ARS2_NOW=str(now),
        )
        command = r'''
. "$ARS2_UPGRADE_LIB"
fwtool() { echo extract >> "$ARS2_TEST_LOG"; return 0; }
ucert() { cat "$ARS2_CERT_DUMP"; }
date() { printf '%s\n' "$ARS2_NOW"; }
fwtool_check_signature() { echo signature >> "$ARS2_TEST_LOG"; return 0; }
v() { printf '%s\n' "$*"; }
ars2_check_image_signature image
'''
        result = subprocess.run(
            ["sh", "-c", command], env=environment, capture_output=True, text=True
        )
        calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
        return result, calls

    def test_validfrom_precedes_signature_verification(self):
        cases = (
            ("before", 99, 100, 0, ["extract", "signature"]),
            ("equal", 100, 100, 0, ["extract", "signature"]),
            ("future", 100, 99, 1, ["extract"]),
            ("future chain element", 100, 99, 1, ["extract"]),
            ("missing", None, 100, 1, ["extract"]),
        )
        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            root = Path(temporary)
            for index, (name, validfrom, now, status, calls) in enumerate(cases):
                with self.subTest(name=name):
                    case = root / str(index)
                    case.mkdir()
                    dump = '"ucert": {\n'
                    if validfrom is not None:
                        values = [validfrom]
                        if name == "future chain element":
                            values.insert(0, 1)
                        dump += "".join(f'  "validfrom": {value},\n' for value in values)
                    dump += '  "expiresat": 200\n}\n'
                    result, actual_calls = self.run_preflight(case, dump, now)
                    self.assertEqual(result.returncode, status, result.stdout + result.stderr)
                    self.assertEqual(actual_calls, calls)
                    if status:
                        self.assertIn("validfrom", result.stdout + result.stderr)

    def test_prepare_image_rejects_future_validfrom_before_signature(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            root = Path(temporary)
            image = root / "image"
            with tarfile.open(image, "w") as archive:
                directory = tarfile.TarInfo("sysupgrade-ars2")
                directory.type = tarfile.DIRTYPE
                archive.addfile(directory)
                for name in ("CONTROL", "kernel", "dtb", "root", "manifest.json"):
                    member = tarfile.TarInfo(f"sysupgrade-ars2/{name}")
                    member.size = 0
                    archive.addfile(member)
            dump = root / "future.dump"
            dump.write_text('"ucert": { "validfrom": 100, "expiresat": 200 }\n', encoding="utf-8")
            log = root / "calls"
            environment = os.environ.copy()
            environment.update(
                ARS2_UPGRADE_LIB=shell_path(UPGRADE_LIB),
                ARS2_IMAGE=shell_path(image),
                ARS2_CERT_DUMP=shell_path(dump),
                ARS2_TEST_ROOT=shell_path(root),
                ARS2_TEST_LOG=shell_path(log),
            )
            command = r'''
. "$ARS2_UPGRADE_LIB"
ARS2_DIR="$ARS2_TEST_ROOT/upgrade"
ARS2_DISK="$ARS2_TEST_ROOT/emmc"
ARS2_ROOT="$ARS2_TEST_ROOT/p1"
board_name() { printf '%s\n' 'linkease,ars2'; }
grep() { return 0; }
[() {
    if command test "$1" = -b; then return 0; fi
    command '[' "$@"
}
cat() {
    case "$1" in
        */mmcblk0p1/start) echo 262144 ;;
        */mmcblk0p1/size) echo "$ARS2_ROOT_SECTORS" ;;
        *) command cat "$@" ;;
    esac
}
awk() {
    for last do :; done
    if [ "$last" = /proc/mounts ]; then return 0; fi
    command awk "$@"
}
ars2_hex() { echo 55aa; }
ars2_u32() {
    case "$2" in
        454) echo 262144 ;;
        458) echo "$ARS2_ROOT_SECTORS" ;;
        *) return 1 ;;
    esac
}
fwtool() { echo extract >> "$ARS2_TEST_LOG"; return 0; }
ucert() { command cat "$ARS2_CERT_DUMP"; }
date() { echo 99; }
fwtool_check_signature() { echo signature >> "$ARS2_TEST_LOG"; return 1; }
v() { printf '%s\n' "$*"; }
ars2_prepare_image "$ARS2_IMAGE"
'''
            bash = shutil.which("bash")
            self.assertIsNotNone(bash, "bash is required to override the [ builtin")
            result = subprocess.run(
                [bash, "-c", command], env=environment, capture_output=True, text=True
            )
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
            self.assertEqual(calls, ["extract"], result.stdout + result.stderr)
            self.assertIn("validfrom 100", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
