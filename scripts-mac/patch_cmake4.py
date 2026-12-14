#!/usr/bin/env python3
import sys
from pathlib import Path


RULES = {
    "lzo": {
        "version": "2.10",
        "release": "4",
        "old_options": """CMAKE_OPTIONS += \\
\t-DENABLE_SHARED=ON \\
\t-DENABLE_STATIC=ON \\
\t-DBUILD_TESTING=OFF
""",
        "new_options": """CMAKE_OPTIONS += \\
\t-DENABLE_SHARED=ON \\
\t-DENABLE_STATIC=ON \\
\t-DBUILD_TESTING=OFF \\
\t-DCMAKE_POLICY_VERSION_MINIMUM=3.5
""",
    },
    "tini": {
        "version": "0.19.0",
        "release": "2",
        "old_options": "CMAKE_OPTIONS += -DTINI_VERSION_GIT='$(TINI_COMMIT)'\n",
        "new_options": """CMAKE_OPTIONS += -DTINI_VERSION_GIT='$(TINI_COMMIT)' \\
\t-DCMAKE_POLICY_VERSION_MINIMUM=3.5
""",
    },
    "libwebsockets": {
        "version": "4.3.3",
        "release": "1",
        "old_options": "CMAKE_OPTIONS += -DLWS_WITH_ULOOP=ON\n",
        "new_options": """CMAKE_OPTIONS += -DLWS_WITH_ULOOP=ON \\
\t-DCMAKE_POLICY_VERSION_MINIMUM=3.5
""",
    },
    "ttyd": {
        "version": "1.7.3",
        "release": "1",
        "old_options": "include $(INCLUDE_DIR)/cmake.mk\n",
        "new_options": """include $(INCLUDE_DIR)/cmake.mk

CMAKE_OPTIONS += -DCMAKE_POLICY_VERSION_MINIMUM=3.5
""",
    },
    "lucihttp": {
        "version": None,
        "release": "1",
        "old_options": "\t-DBUILD_TESTS=OFF\n",
        "new_options": """\t-DBUILD_TESTS=OFF \\
\t-DCMAKE_POLICY_VERSION_MINIMUM=3.5
""",
    },
    "rpcd-mod-luci": {
        "version": "20240305",
        "release": "1",
        "old_options": "-DLIBNL_LIBS=-lnl-tiny \\\n",
        "new_options": """-DLIBNL_LIBS=-lnl-tiny \\
\t-DCMAKE_POLICY_VERSION_MINIMUM=3.5
""",
    },
    "rpcd-mod-rrdns": {
        "version": "20170710",
        "release": None,
        "old_options": "include $(INCLUDE_DIR)/cmake.mk\n",
        "new_options": """include $(INCLUDE_DIR)/cmake.mk

CMAKE_OPTIONS += -DCMAKE_POLICY_VERSION_MINIMUM=3.5
""",
    },
}
OPTION = "-DCMAKE_POLICY_VERSION_MINIMUM=3.5"


def main():
    path = Path(sys.argv[1])
    package = path.parent.name
    if package not in RULES:
        raise SystemExit(f"no CMake 4 compatibility rule for {package}")
    rule = RULES[package]
    text = path.read_text(encoding="utf-8")
    new_release = "PKG_RELEASE:=2\n" if rule["release"] is None else f"PKG_RELEASE:={int(rule['release']) + 1}\n"
    if OPTION in text:
        if text.count(OPTION) != 1 or text.count(new_release) != 1 or rule["new_options"] not in text:
            raise SystemExit(f"unexpected partially patched {package} Makefile in {path}")
        return
    version = f"PKG_VERSION:={rule['version']}\n" if rule["version"] else ""
    if (version and text.count(version) != 1) or text.count(rule["old_options"]) != 1:
        raise SystemExit(f"CMake 4 compatibility patch did not apply to {package} at {path}")
    if rule["release"] is None:
        if "PKG_RELEASE:=" in text:
            raise SystemExit(f"unexpected explicit release in {package} Makefile")
        text = text.replace(version, version + new_release, 1)
    else:
        old_release = f"PKG_RELEASE:={rule['release']}\n"
        if text.count(old_release) != 1:
            raise SystemExit(f"CMake 4 compatibility patch did not apply to {package} at {path}")
        text = text.replace(old_release, new_release, 1)
    text = text.replace(rule["old_options"], rule["new_options"], 1)
    path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
