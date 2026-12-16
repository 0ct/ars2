// SPDX-License-Identifier: GPL-2.0-only
#include <linux/clk-provider.h>
#include <linux/delay.h>
#include <linux/io.h>
#include <linux/mod_devicetable.h>
#include <linux/platform_device.h>
#include <linux/slab.h>
#include <linux/spinlock.h>

#define ARS2_SCPU_FREQ_OFFSET 0x4
#define ARS2_SCPU_FREQ_MASK 0x7ffff
#define ARS2_SCPU_DIV_SHIFT 7
#define ARS2_SCPU_DIV_MASK 0x3
#define ARS2_SCPU_SSC_CONTROL_OFFSET 0x0
#define ARS2_SCPU_SSC_READY_OFFSET 0x1c
#define ARS2_SCPU_SSC_READY BIT(20)
#define ARS2_SCPU_SSC_ENABLE 5
#define ARS2_SCPU_SSC_UPDATE 4
#define ARS2_SCPU_SSC_RETRIES 20000

struct ars2_scpu {
	void __iomem *pll;
	void __iomem *divider;
	spinlock_t lock;
	struct clk_hw hw;
};

static const struct {
	u32 value;
	unsigned long rate;
} ars2_scpu_rates[] = {
	{ (34 << 11) | 75, 1000000000 },
	{ (37 << 11) | 1517, 1100000000 },
	{ (41 << 11) | 910, 1200000000 },
	{ (45 << 11) | 303, 1300000000 },
	{ (48 << 11) | 1745, 1400000000 },
	{ (52 << 11) | 1137, 1500000000 },
	{ (56 << 11) | 531, 1600000000 },
	{ (63 << 11) | 1365, 1800000000 },
	{ (41 << 11) | 1024, 1200000000 },
	{ (45 << 11) | 1024, 1300000000 },
	{ (48 << 11) | 1744, 1503000000 },
};

static unsigned long ars2_scpu_recalc_rate(struct clk_hw *hw,
					   unsigned long parent_rate)
{
	struct ars2_scpu *scpu = container_of(hw, struct ars2_scpu, hw);
	u32 divider_register, frequency, value, divider_code;
	unsigned long flags;
	unsigned long rate = 0;
	int i;

	if (parent_rate != 27000000)
		return 0;

	spin_lock_irqsave(&scpu->lock, flags);
	divider_register = readl(scpu->divider);
	frequency = readl(scpu->pll + ARS2_SCPU_FREQ_OFFSET);
	spin_unlock_irqrestore(&scpu->lock, flags);
	value = frequency & ARS2_SCPU_FREQ_MASK;
	divider_code = (divider_register >> ARS2_SCPU_DIV_SHIFT) &
		       ARS2_SCPU_DIV_MASK;

	for (i = 0; i < ARRAY_SIZE(ars2_scpu_rates); i++) {
		if (value == ars2_scpu_rates[i].value) {
			rate = ars2_scpu_rates[i].rate;
			break;
		}
	}

	if (!rate) {
		pr_warn_ratelimited("ars2-scpu: unknown frequency value %#x\n",
				    frequency);
		return 0;
	}

	switch (divider_code) {
	case 0:
		return rate;
	case 2:
		return rate / 2;
	case 3:
		return rate / 4;
	default:
		pr_warn_ratelimited("ars2-scpu: invalid divider code %u\n",
				    divider_code);
		return 0;
	}
}

#ifdef CONFIG_CLK_ARS2_SCPU_DVFS
static long ars2_scpu_round_rate(struct clk_hw *hw, unsigned long rate,
				 unsigned long *parent_rate)
{
	if (*parent_rate != 27000000)
		return 0;

	switch (rate) {
	case 800000000:
	case 900000000:
		return rate;
	default:
		return 0;
	}
}

static int ars2_scpu_set_rate(struct clk_hw *hw, unsigned long rate,
			      unsigned long parent_rate)
{
	struct ars2_scpu *scpu = container_of(hw, struct ars2_scpu, hw);
	unsigned long flags;
	u32 target;
	u32 value;
	int retry;
	bool ready = false;

	if (parent_rate != 27000000)
		return -EINVAL;

	switch (rate) {
	case 800000000:
		target = (56 << 11) | 531;
		break;
	case 900000000:
		target = (63 << 11) | 1365;
		break;
	default:
		return -EINVAL;
	}

	spin_lock_irqsave(&scpu->lock, flags);
	value = readl(scpu->divider);
	if (((value >> ARS2_SCPU_DIV_SHIFT) & ARS2_SCPU_DIV_MASK) != 2) {
		spin_unlock_irqrestore(&scpu->lock, flags);
		return -EOPNOTSUPP;
	}
	value = readl(scpu->pll + ARS2_SCPU_SSC_CONTROL_OFFSET);
	writel((value & ~0x7) | ARS2_SCPU_SSC_UPDATE,
	       scpu->pll + ARS2_SCPU_SSC_CONTROL_OFFSET);
	value = readl(scpu->pll + ARS2_SCPU_FREQ_OFFSET);
	writel((value & ~ARS2_SCPU_FREQ_MASK) | target,
	       scpu->pll + ARS2_SCPU_FREQ_OFFSET);
	value = readl(scpu->pll + ARS2_SCPU_SSC_CONTROL_OFFSET);
	writel((value & ~0x7) | ARS2_SCPU_SSC_ENABLE,
	       scpu->pll + ARS2_SCPU_SSC_CONTROL_OFFSET);

	for (retry = 0; retry < ARS2_SCPU_SSC_RETRIES; retry++) {
		if (readl(scpu->pll + ARS2_SCPU_SSC_READY_OFFSET) &
		    ARS2_SCPU_SSC_READY) {
			ready = true;
			break;
		}
		udelay(1);
	}
	spin_unlock_irqrestore(&scpu->lock, flags);

	if (!ready)
		return -ETIME;
	if (ars2_scpu_recalc_rate(hw, parent_rate) != rate)
		return -EIO;
	return 0;
}
#endif

static const struct clk_ops ars2_scpu_ops = {
	.recalc_rate = ars2_scpu_recalc_rate,
#ifdef CONFIG_CLK_ARS2_SCPU_DVFS
	.round_rate = ars2_scpu_round_rate,
	.set_rate = ars2_scpu_set_rate,
#endif
};

static int ars2_scpu_probe(struct platform_device *pdev)
{
	static const char * const parent_names[] = { "osc27M" };
	struct device *dev = &pdev->dev;
	struct clk_init_data init = { };
	struct ars2_scpu *scpu;
	int ret;

	scpu = devm_kzalloc(dev, sizeof(*scpu), GFP_KERNEL);
	if (!scpu)
		return -ENOMEM;
	spin_lock_init(&scpu->lock);

	scpu->pll = devm_platform_ioremap_resource(pdev, 0);
	if (IS_ERR(scpu->pll))
		return PTR_ERR(scpu->pll);

	scpu->divider = devm_platform_ioremap_resource(pdev, 1);
	if (IS_ERR(scpu->divider))
		return PTR_ERR(scpu->divider);

	init.name = "scpu";
	init.ops = &ars2_scpu_ops;
	init.parent_names = parent_names;
	init.num_parents = ARRAY_SIZE(parent_names);
	init.flags = CLK_GET_RATE_NOCACHE | CLK_IGNORE_UNUSED;
	scpu->hw.init = &init;

	ret = devm_clk_hw_register(dev, &scpu->hw);
	if (ret)
		return ret;

	ret = devm_of_clk_add_hw_provider(dev, of_clk_hw_simple_get, &scpu->hw);
	if (ret)
		return ret;

	dev_info(dev, "registered SCPU clock at %lu Hz\n",
		 clk_hw_get_rate(&scpu->hw));
	return 0;
}

static const struct of_device_id ars2_scpu_match[] = {
	{ .compatible = "linkease,ars2-scpu-clock" },
	{ }
};

static struct platform_driver ars2_scpu_driver = {
	.probe = ars2_scpu_probe,
	.driver = {
		.name = "ars2-scpu-clock",
		.of_match_table = ars2_scpu_match,
	},
};
module_platform_driver(ars2_scpu_driver);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Read-only LinkEase ARS2 SCPU clock driver");
