SHELL := /bin/sh
ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
export ARS2_WORK ?= $(ROOT)
export ISTOREOS ?= $(ROOT)/.build/istoreos
export FORCE_UNSAFE_CONFIGURE := 1
ARS2_BUILD_PROFILE ?= pure
export ARS2_BUILD_PROFILE
JOBS ?= $(shell getconf _NPROCESSORS_ONLN 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 1)
ifeq ($(shell uname),Darwin)
SETUP := ./scripts-mac/mac_setup.sh
else
SETUP := ./scripts/apply_ars2.sh
endif

.PHONY: prepare build verify

prepare:
	python3 scripts/validate_install_acceptance.py
	python3 scripts/prepare_upstream.py
	cd "$(ISTOREOS)" && ./scripts/feeds update -a && ./scripts/feeds install -a
	python3 scripts/sync_components.py --check --profile "$(ARS2_BUILD_PROFILE)"
	$(SETUP)
	python3 scripts/validate_build_profile.py "$(ISTOREOS)/.config" --profile "$(ARS2_BUILD_PROFILE)"
	python3 scripts/sync_components.py --check --final --profile "$(ARS2_BUILD_PROFILE)"

build: prepare
	$(MAKE) -C "$(ISTOREOS)" -j"$(JOBS)"

verify:
	python3 -m py_compile scripts/*.py scripts-mac/*.py istoreos-tree/scripts/*.py
	python3 -m unittest discover -s tests -p 'test_*.py'
	sh -n scripts/apply_ars2.sh scripts-mac/mac_setup.sh
	sh -n istoreos-tree/target/linux/armsr/base-files/usr/sbin/*
	sh -n istoreos-tree/target/linux/armsr/base-files/etc/init.d/*
	sh -n istoreos-tree/target/linux/armsr/base-files/etc/uci-defaults/*
	sh -n istoreos-tree/target/linux/armsr/base-files/etc/board.d/*
	sh -n istoreos-tree/target/linux/armsr/base-files/usr/libexec/platform/packet-steering.sh
	test -x istoreos-tree/target/linux/armsr/base-files/etc/board.d/02-ars2-leds
	test -x istoreos-tree/target/linux/armsr/base-files/etc/board.d/20_ars2_network
	test -x istoreos-tree/target/linux/armsr/base-files/usr/libexec/platform/packet-steering.sh
	test -x istoreos-tree/target/linux/armsr/base-files/usr/sbin/ars2-apk-overlay-reconcile
	test -x istoreos-tree/target/linux/armsr/base-files/usr/sbin/ars2-apk-repositories
	test -x istoreos-tree/target/linux/armsr/base-files/usr/sbin/ars2-ota
	sh -n istoreos-tree/target/linux/armsr/base-files/lib/upgrade/ars2.sh
	shellcheck scripts/apply_ars2.sh scripts-mac/mac_setup.sh scripts-mac/mac_integrate.sh istoreos-tree/target/linux/armsr/base-files/usr/sbin/* istoreos-tree/target/linux/armsr/base-files/etc/init.d/* istoreos-tree/target/linux/armsr/base-files/etc/uci-defaults/* istoreos-tree/target/linux/armsr/base-files/etc/board.d/* istoreos-tree/target/linux/armsr/base-files/etc/rc.button/* istoreos-tree/target/linux/armsr/base-files/usr/libexec/platform/packet-steering.sh istoreos-tree/target/linux/armsr/base-files/lib/upgrade/ars2.sh
	git diff --check
