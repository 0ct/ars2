import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILD_WORKFLOW = ROOT / ".github/workflows/build.yml"
SPEC = importlib.util.spec_from_file_location(
    "validate_build_profile", ROOT / "scripts/validate_build_profile.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ResolvedBuildProfileTest(unittest.TestCase):
    def write_config(self, directory, packages):
        path = Path(directory) / ".config"
        path.write_text(
            "\n".join(f"CONFIG_PACKAGE_{package}=y" for package in packages) + "\n",
            encoding="utf-8",
        )
        return path

    def test_pure_profile_accepts_base_dns_and_rejects_proxy_packages(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = self.write_config(temporary, {"dnsmasq"})
            MODULE.validate_profile(config, "pure")
            config.write_text(
                "CONFIG_PACKAGE_dnsmasq=y\nCONFIG_PACKAGE_xfrpc=y\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "unexpectedly selects: xfrpc"):
                MODULE.validate_profile(config, "pure")

    def test_proxy_profile_requires_bundle_and_nftset_symbols(self):
        packages = MODULE.PROFILES["proxy-bundles"]["required"]
        with tempfile.TemporaryDirectory() as temporary:
            config = self.write_config(temporary, packages)
            MODULE.validate_profile(config, "proxy-bundles")
            config.write_text("CONFIG_PACKAGE_dnsmasq-full=y\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "missing packages"):
                MODULE.validate_profile(config, "proxy-bundles")

    def test_proxy_fragment_symbols_match_profile_package_constraints(self):
        fragment = ROOT / "istoreos-tree/profiles/proxy-bundles.config.fragment"
        packages = {
            line[len("CONFIG_PACKAGE_"):].split("=", 1)[0]
            for line in fragment.read_text(encoding="utf-8").splitlines()
            if line.startswith("CONFIG_PACKAGE_") and line.endswith("=y")
        }
        self.assertEqual(packages, MODULE.PROFILES["proxy-bundles"]["required"])
        self.assertTrue(packages <= MODULE.PROFILES["pure"]["forbidden"])

    def test_cli_defaults_to_pure_and_rejects_unknown_profile(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = self.write_config(temporary, {"dnsmasq"})
            environment = dict(os.environ)
            environment.pop("ARS2_BUILD_PROFILE", None)
            default = subprocess.run(
                [sys.executable, str(ROOT / "scripts/validate_build_profile.py"), str(config)],
                env=environment,
                capture_output=True,
                text=True,
            )
            self.assertEqual(default.returncode, 0, default.stderr)
            self.assertIn("profile pure: PASS", default.stdout)

            invalid = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/validate_build_profile.py"),
                    str(config),
                    "--profile",
                    "unexpected",
                ],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(invalid.returncode, 0)

    def test_profiles_reject_mutually_incompatible_dnsmasq_symbols(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = self.write_config(temporary, {"dnsmasq", "dnsmasq-full"})
            with self.assertRaisesRegex(ValueError, "pure profile unexpectedly selects"):
                MODULE.validate_profile(config, "pure")
            with self.assertRaisesRegex(ValueError, "proxy-bundles profile unexpectedly selects"):
                MODULE.validate_profile(config, "proxy-bundles")

    def test_ci_firmware_build_runs_profile_gate_before_openwrt_make(self):
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        workflow = BUILD_WORKFLOW.read_text(encoding="utf-8")
        build_job = workflow.split("\n  build:\n", 1)[1].split("\n  release:\n", 1)[0]
        prepare_step = build_job.split("- name: Prepare ARS2 source tree\n", 1)[1].split("\n      - name:", 1)[0]
        full_build_step = build_job.split("- name: Build ARS2\n", 1)[1].split("\n      - name:", 1)[0]
        self.assertIn("run: /usr/bin/time -v make prepare", prepare_step)
        self.assertIn('run: /usr/bin/time -v make -C .build/istoreos -j"$(nproc)" V=s', full_build_step)
        self.assertIn("build: prepare", makefile)
        self.assertIn("ARS2_BUILD_PROFILE ?= pure", makefile)
        self.assertIn("export ARS2_BUILD_PROFILE", makefile)
        self.assertIn('$(SETUP)', makefile)
        self.assertIn('"$(ARS2_BUILD_PROFILE)"', makefile)
        self.assertIn("scripts/validate_build_profile.py", makefile)

    def test_macos_setup_reaches_shared_profile_gate(self):
        setup = (ROOT / "scripts-mac/mac_setup.sh").read_text(encoding="utf-8")
        apply_script = (ROOT / "scripts/apply_ars2.sh").read_text(encoding="utf-8")
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        self.assertIn('"$WIN/scripts/apply_ars2.sh"', setup)
        self.assertNotIn("ARS2_BUILD_PROFILE=", setup)
        self.assertIn('"${ARS2_BUILD_PROFILE:-pure}"', apply_script)
        self.assertIn("scripts/validate_build_profile.py", makefile)

    def test_selected_packages_uses_last_definition_and_ignores_non_builtin_values(self):
        config = """CONFIG_PACKAGE_dnsmasq=y
CONFIG_PACKAGE_xfrpc=y
# CONFIG_PACKAGE_xfrpc is not set
# CONFIG_PACKAGE_luci-app-xfrpc is not set
CONFIG_PACKAGE_xfrpc=m
CONFIG_PACKAGE_kmod-tun=\"module-name\"
CONFIG_SIGNED_PACKAGES=y
CONFIG_PACKAGE_dnsmasq=n
CONFIG_PACKAGE_dnsmasq=y
"""
        self.assertEqual(MODULE.selected_packages(config), {"dnsmasq"})
        self.assertNotIn(
            "xfrpc",
            MODULE.selected_packages("CONFIG_PACKAGE_xfrpc=y\n# CONFIG_PACKAGE_xfrpc is not set\n"),
        )


if __name__ == "__main__":
    unittest.main()
