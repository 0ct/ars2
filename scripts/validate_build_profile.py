#!/usr/bin/env python3
import argparse
from pathlib import Path


PROFILES = {
    "pure": {
        "required": {"dnsmasq"},
        "forbidden": {
            "dnsmasq-full",
            "dnsmasq_full_dhcp",
            "dnsmasq_full_dhcpv6",
            "dnsmasq_full_nftset",
            "dnsmasq_full_conntrack",
            "xfrpc",
            "luci-app-xfrpc",
            "luci-app-openclash",
            "kmod-tun",
            "kmod-nft-tproxy",
            "kmod-nf-conntrack-netlink",
            "kmod-inet-diag",
            "ruby",
            "ruby-yaml",
        },
    },
    "proxy-bundles": {
        "required": {
            "dnsmasq-full",
            "dnsmasq_full_dhcp",
            "dnsmasq_full_dhcpv6",
            "dnsmasq_full_nftset",
            "dnsmasq_full_conntrack",
            "xfrpc",
            "luci-app-xfrpc",
            "kmod-tun",
            "kmod-nft-tproxy",
            "kmod-nf-conntrack-netlink",
            "kmod-inet-diag",
            "ruby",
            "ruby-yaml",
        },
        "forbidden": {"dnsmasq", "luci-app-openclash"},
    },
}


def selected_packages(config_text):
    package_values = {}
    for line in config_text.splitlines():
        if line.startswith("# CONFIG_PACKAGE_") and line.endswith(" is not set"):
            name = line[len("# CONFIG_PACKAGE_"):-len(" is not set")]
            package_values[name] = "n"
        elif line.startswith("CONFIG_PACKAGE_") and "=" in line:
            name, value = line[len("CONFIG_PACKAGE_"):].split("=", 1)
            package_values[name] = value
    return {name for name, value in package_values.items() if value == "y"}


def validate_profile(config_path, profile):
    if profile not in PROFILES:
        raise ValueError(f"unsupported build profile: {profile}")
    selected = selected_packages(Path(config_path).read_text(encoding="utf-8"))
    expected = PROFILES[profile]
    missing = sorted(expected["required"] - selected)
    unexpected = sorted(expected["forbidden"] & selected)
    failures = []
    if missing:
        failures.append(f"{profile} profile missing packages: {', '.join(missing)}")
    if unexpected:
        failures.append(f"{profile} profile unexpectedly selects: {', '.join(unexpected)}")
    if failures:
        raise ValueError("; ".join(failures))
    return selected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    parser.add_argument("--profile", choices=tuple(PROFILES), default="pure")
    args = parser.parse_args()
    validate_profile(args.config, args.profile)
    print(f"resolved build profile {args.profile}: PASS")


if __name__ == "__main__":
    main()
