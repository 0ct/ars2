# 外部模块 Kbuild：RTD129x SATA（ahci_rtk + phy-rtk-sata）4.9 → 6.12 移植
obj-m := ahci_rtk.o phy-rtk-sata.o chip_stub.o

ccflags-y := -I$(src)/include -I$(srctree)/drivers/ata -DCONFIG_ARCH_RTD129x \
	-DRTK_PM_STATE=PM_SUSPEND_MEM \
	-Wno-unused-variable -Wno-unused-function \
	-Wno-error=missing-prototypes -Wno-error=empty-body \
	-Wno-error=format -Wno-error=address -Wno-error=int-conversion \
	-Wno-error=implicit-function-declaration \
	-Wno-error=discarded-qualifiers -Wno-error=implicit-fallthrough
