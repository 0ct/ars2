#!/usr/bin/env python3
import os


PROFILES = {"pure", "proxy-bundles"}


def selected_profile(value=None):
    profile = value if value is not None else os.environ.get("ARS2_BUILD_PROFILE", "pure")
    if profile not in PROFILES:
        raise ValueError(f"unsupported ARS2_BUILD_PROFILE: {profile}")
    return profile
