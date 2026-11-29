// SPDX-License-Identifier: GPL-2.0
/* RTD 芯片信息桩：面向 RTD1296，revision 从 SB2 CHIP_REV 寄存器读取映射 */
#include <linux/io.h>
#include "soc/realtek/rtk_chip.h"

#define RTD129X_SB2_BASE	0x9801A000
#define RTD129X_CHIP_REV_REG	0x00000204

int get_rtd_chip_id(void)
{
	return CHIP_ID_RTD1296;
}

int get_rtd_chip_revision(void)
{
	void __iomem *addr = ioremap(RTD129X_SB2_BASE + RTD129X_CHIP_REV_REG, 4);
	int val;
	int rev;

	if (!addr)
		return RTD_CHIP_B00;
	val = readl(addr);
	iounmap(addr);

	switch (val) {
	case 0x00000000:
		rev = RTD_CHIP_A00;
		break;
	case 0x00010000:
		rev = RTD_CHIP_A01;
		break;
	case 0x00020000:
		rev = RTD_CHIP_B00;
		break;
	case 0x00030000:
		rev = RTD_CHIP_B01;
		break;
	default:
		rev = RTD_CHIP_B00;
		break;
	}
	return rev;
}
