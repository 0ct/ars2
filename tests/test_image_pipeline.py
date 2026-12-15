import importlib.util
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
IMAGE_MAKEFILE = ROOT / "istoreos-tree/target/linux/armsr/image/Makefile"
BUILD_WORKFLOW = ROOT / ".github/workflows/build.yml"
PATCH = ROOT / "scripts/patch_kernel_olddefconfig.py"
SPEC = importlib.util.spec_from_file_location("patch_kernel_olddefconfig", PATCH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
CONFIG = ROOT / "istoreos-tree/config.fragment"


class ARS2ImagePipelineTest(unittest.TestCase):
    def test_size_guards_run_before_padding(self):
        lines = IMAGE_MAKEFILE.read_text(encoding="utf-8").splitlines()
        for variable, limit in (
            ("KERNEL :=", "21672448"),
            ("IMAGE/sysupgrade.img/squashfs :=", "134209536"),
        ):
            matches = [
                line for line in lines
                if line.strip().startswith(variable) and f"pad-to {limit}" in line
            ]
            self.assertEqual(len(matches), 1)
            pipeline = matches[0]
            self.assertLess(
                pipeline.index(f"check-size {limit}"),
                pipeline.index(f"pad-to {limit}"),
            )
    def test_kernel_configuration_uses_olddefconfig_once(self):
        text = '\t}\n' + MODULE.MARKER + ' headers_install\n'
        patched = MODULE.patch(text)
        self.assertEqual(patched.count(MODULE.INSERT), 1)
        self.assertLess(patched.index(MODULE.INSERT), patched.index(MODULE.MARKER))
        self.assertEqual(MODULE.patch(patched), patched)

    def test_maintenance_packages_are_selected(self):
        text = CONFIG.read_text(encoding="utf-8")
        self.assertIn("CONFIG_PACKAGE_kmod-fs-exfat=y", text)
        self.assertIn("CONFIG_PACKAGE_openssh-sftp-server=y", text)
    def test_upstream_lock_prs_trigger_build(self):
        text = BUILD_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("pull_request:", text)
        self.assertIn("- upstream.lock", text)

    def test_acceptance_cli_is_verified(self):
        text = BUILD_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("working-directory: tools/ars2-cli", text)
        self.assertIn("cargo clippy --all-targets -- -D warnings", text)
        self.assertIn("cargo test", text)
        self.assertIn("cargo build --release", text)

    def test_proxy_runtime_packages_are_selected(self):
        text = CONFIG.read_text(encoding="utf-8")
        for symbol in (
            "dnsmasq-full",
            "ruby",
            "ruby-yaml",
            "kmod-tun",
            "kmod-nft-tproxy",
            "kmod-nf-conntrack-netlink",
            "kmod-inet-diag",
            "xfrpc",
            "luci-app-ars2-xfrpc",
        ):
            self.assertIn(f"CONFIG_PACKAGE_{symbol}=y", text)
        self.assertIn("# CONFIG_PACKAGE_luci-app-xfrpc is not set", text)
        self.assertIn("CONFIG_PACKAGE_dnsmasq_full_nftset=y", text)
        self.assertIn("CONFIG_PACKAGE_dnsmasq_full_dhcpv6=y", text)
        self.assertIn("# CONFIG_PACKAGE_dnsmasq is not set", text)
        self.assertIn("# CONFIG_RUBY_ENABLE_YJIT is not set", text)

    def test_openclash_installer_is_executable_in_git(self):
        path = "istoreos-tree/target/linux/armsr/base-files/usr/sbin/ars2-openclash-install"
        entry = subprocess.check_output(["git", "ls-files", "-s", "--", path], cwd=ROOT, text=True)
        self.assertTrue(entry.startswith("100755 "), entry.strip())


if __name__ == "__main__":
    unittest.main()
