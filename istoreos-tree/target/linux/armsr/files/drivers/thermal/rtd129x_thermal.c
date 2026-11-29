// SPDX-License-Identifier: GPL-2.0
/* RTD129x thermal sensor, based on the vendor 4.9 driver and the 6.x thermal_of API. */

#include <linux/bitfield.h>
#include <linux/delay.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/thermal.h>

#include "thermal_hwmon.h"

#define TM_SENSOR_CTRL2		0x08
#define TM_SENSOR_STATUS1	0x18
#define TM_SENSOR_STATUS2	0x1c

#define RTD129X_SENSOR_ARM	0x01904001
#define RTD129X_SENSOR_GO	0x01924001

struct rtd129x_thermal {
	void __iomem *base;
};

static void rtd129x_thermal_reset(struct rtd129x_thermal *priv)
{
	writel(RTD129X_SENSOR_ARM, priv->base + TM_SENSOR_CTRL2);
	writel(RTD129X_SENSOR_GO, priv->base + TM_SENSOR_CTRL2);
	usleep_range(25000, 26000);
}

static int rtd129x_thermal_read(struct rtd129x_thermal *priv)
{
	u32 value = readl_relaxed(priv->base + TM_SENSOR_STATUS1);

	return sign_extend32(value & GENMASK(17, 0), 17) * 1000 / 1024;
}

static int rtd129x_thermal_get_temp(struct thermal_zone_device *tz, int *temp)
{
	struct rtd129x_thermal *priv = thermal_zone_device_priv(tz);
	u32 status;
	int value;

	value = rtd129x_thermal_read(priv);
	status = readl_relaxed(priv->base + TM_SENSOR_STATUS2);
	if ((value >= -3000 && value <= 150000) && status != 0 && status != 0x3fffff) {
		*temp = value;
		return 0;
	}

	rtd129x_thermal_reset(priv);
	value = rtd129x_thermal_read(priv);
	status = readl_relaxed(priv->base + TM_SENSOR_STATUS2);
	if (value < -3000 || value > 150000 || status == 0 || status == 0x3fffff)
		return -EIO;

	*temp = value;
	return 0;
}

static const struct thermal_zone_device_ops rtd129x_thermal_ops = {
	.get_temp = rtd129x_thermal_get_temp,
};

static int rtd129x_thermal_probe(struct platform_device *pdev)
{
	struct rtd129x_thermal *priv;
	struct thermal_zone_device *tz;

	priv = devm_kzalloc(&pdev->dev, sizeof(*priv), GFP_KERNEL);
	if (!priv)
		return -ENOMEM;

	priv->base = devm_platform_ioremap_resource(pdev, 0);
	if (IS_ERR(priv->base))
		return PTR_ERR(priv->base);

	rtd129x_thermal_reset(priv);

	tz = devm_thermal_of_zone_register(&pdev->dev, 0, priv, &rtd129x_thermal_ops);
	if (IS_ERR(tz))
		return dev_err_probe(&pdev->dev, PTR_ERR(tz),
				     "failed to register thermal zone\n");

	devm_thermal_add_hwmon_sysfs(&pdev->dev, tz);
	return 0;
}

static const struct of_device_id rtd129x_thermal_dt_ids[] = {
	{ .compatible = "realtek,rtd129x-thermal-sensor" },
	{ }
};

static struct platform_driver rtd129x_thermal_driver = {
	.probe = rtd129x_thermal_probe,
	.driver = {
		.name = "rtd129x-thermal",
		.of_match_table = rtd129x_thermal_dt_ids,
	},
};
builtin_platform_driver(rtd129x_thermal_driver);
