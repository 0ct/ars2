obj-m += rtd1295_hwnat.o

rtd1295_hwnat-y := \
	rtl_nic.o \
	rtl865xc_swNic.o \
	rtl819x_swNic.o \
	common/rtl865x_vlan.o \
	common/rtl865x_netif.o \
	common/rtl865x_eventMgr.o \
	AsicDriver/rtl865x_asicBasic.o \
	AsicDriver/rtl865x_asicCom.o \
	AsicDriver/rtl865x_asicL2.o \
	AsicDriver/rtl865xC_hs.o \
	AsicDriver/rtd129x_clk.o \
	l2Driver/rtl865x_fdb.o

ccflags-y += -I$(src)/include -I$(src) -I$(src)/AsicDriver -I$(src)/common
ccflags-y += -DCONFIG_RTD_1295_HWNAT=1 -DCONFIG_RTL_819X=1 -DCONFIG_RTL_8197F=1
ccflags-y += -DCONFIG_RTL_819X_SWCORE=1 -DCONFIG_RTL_PROC_NEW=1
ccflags-y += -DCONFIG_RTL_LAYERED_DRIVER=1 -DCONFIG_RTL_LAYERED_ASIC_DRIVER=1
ccflags-y += -DCONFIG_RTL_LAYERED_DRIVER_ACL=1 -DCONFIG_RTL_LAYERED_DRIVER_L2=1
ccflags-y += -DCONFIG_RTL_HW_L2_ONLY=1 -DCONFIG_RTL_NETIF_MAPPING=1
ccflags-y += -DCONFIG_RTL_MULTI_LAN_DEV=1 -DCONFIG_RTL_ETH_NAPI_SUPPORT=1
ccflags-y += -DCONFIG_OPENWRT_SDK=1 -DCONFIG_DEFAULTS_KERNEL_2_6=1
ccflags-y += -include $(src)/compat.h
ccflags-y += -DRTL865X_OVER_KERNEL -DRTL865X_OVER_LINUX -D__KERNEL__
ccflags-y += -Wno-error

ifeq ($(origin ISTOREOS), undefined)
$(error Set ISTOREOS to the iStoreOS source directory)
endif
KDIR ?= $(ISTOREOS)/build_dir/target-aarch64_generic_musl/linux-armsr_armv8/linux-6.12.94

modules:
	$(MAKE) -C $(KDIR) M=$(CURDIR) modules

clean:
	$(MAKE) -C $(KDIR) M=$(CURDIR) clean
