# 外部模块 Kbuild：RTD129x 内置 GMAC（r8169soc）4.9 → 6.12 移植
obj-m := r8169soc_mod.o
r8169soc_mod-y := r8169soc.o chip_stub.o

ccflags-y := -I$(src)/include -DCONFIG_ARCH_RTD129x \
	-DRTK_PM_STATE=PM_SUSPEND_MEM \
	-Wno-unused-variable -Wno-unused-function \
	-Wno-error=missing-prototypes -Wno-error=empty-body \
	-Wno-error=format -Wno-error=address -Wno-error=int-conversion \
	-Wno-error=implicit-function-declaration \
	-Wno-error=discarded-qualifiers -Wno-error=implicit-fallthrough
