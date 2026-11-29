# 外部模块 Kbuild：RTD129x eMMC host 驱动（4.9 → 6.12 移植）
obj-m := rtkemmc_mod.o
rtkemmc_mod-y := rtkemmc.o lockapi_stub.o

ccflags-y := -I$(src)/include -DCONFIG_ARCH_RTD129x \
	-Wno-unused-variable -Wno-unused-function \
	-Wno-error=missing-prototypes -Wno-error=empty-body \
	-Wno-error=format -Wno-error=address -Wno-error=int-conversion \
	-Wno-error=implicit-function-declaration
