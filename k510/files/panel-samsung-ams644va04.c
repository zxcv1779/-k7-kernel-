// SPDX-License-Identifier: GPL-2.0-only
/*
 * Samsung AMS644VA04 AMOLED DSI video mode panel driver (Linux 5.10 API)
 *
 * 1080x2400, 4 lanes, RGB888, 60 Hz, burst video mode.
 * Found in the OPPO K7 / Reno3 Youth (PCLM50).
 * The initialisation sequences were extracted from the real OPPO K7
 * downstream device tree (dtbo entry for project 19125,
 * "samsung ams644va04 amoled fhd+ panel").
 */
#include <linux/backlight.h>
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/regulator/consumer.h>
#include <drm/drm_mipi_dsi.h>
#include <drm/drm_modes.h>
#include <drm/drm_panel.h>

#define AMS644VA04_WIDTH		1080
#define AMS644VA04_HEIGHT		2400
#define AMS644VA04_MAX_BRIGHTNESS	0x7ff
#define AMS644VA04_DEFAULT_BRIGHTNESS	0x190

struct ams644va04 {
	struct drm_panel panel;
	struct mipi_dsi_device *dsi;
	struct gpio_desc *reset_gpio;
	struct regulator_bulk_data *supplies;
	struct backlight_device *bl;
	bool prepared;
};

static const char * const ams644va04_supply_names[] = {
	"vddio",
	"vdd",
};

static inline struct ams644va04 *to_ams644va04(struct drm_panel *panel)
{
	return container_of(panel, struct ams644va04, panel);
}

static int ams644va04_write(struct ams644va04 *ctx, u8 cmd,
			    const u8 *data, size_t len)
{
	ssize_t ret;

	ret = mipi_dsi_dcs_write(ctx->dsi, cmd, data, len);
	if (ret < 0) {
		dev_err(&ctx->dsi->dev, "DCS write 0x%02x failed: %zd\n", cmd, ret);
		return ret;
	}
	return 0;
}

static int ams644va04_set_brightness(struct ams644va04 *ctx, unsigned int brightness)
{
	u8 buf[2] = { (brightness >> 8) & 0x07, brightness & 0xff };

	return ams644va04_write(ctx, 0x51, buf, sizeof(buf));
}

static int ams644va04_send_on(struct ams644va04 *ctx)
{
	int ret;

	ret = mipi_dsi_dcs_exit_sleep_mode(ctx->dsi);
	if (ret < 0)
		return ret;
	msleep(20);
	ret = mipi_dsi_dcs_set_tear_on(ctx->dsi, MIPI_DSI_DCS_TEAR_MODE_VBLANK);
	if (ret < 0)
		return ret;

	ret = ams644va04_write(ctx, 0xfc, (const u8[]){0x5a, 0x5a}, 2);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0xb0, (const u8[]){0x03}, 1);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0xed, (const u8[]){0x40, 0xff, 0x08, 0x87,
				 0xa4, 0x4a, 0x73, 0xe2, 0x9f, 0x00}, 10);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0xfc, (const u8[]){0xa5, 0xa5}, 2);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0xf0, (const u8[]){0x5a, 0x5a}, 2);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0xea, (const u8[]){0x48}, 1);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0xf0, (const u8[]){0xa5, 0xa5}, 2);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0xf0, (const u8[]){0x5a, 0x5a}, 2);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0xb0, (const u8[]){0x05}, 1);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0xb3, (const u8[]){0x07}, 1);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0xf0, (const u8[]){0xa5, 0xa5}, 2);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0x55, (const u8[]){0x00}, 1);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0x53, (const u8[]){0x20}, 1);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0xf0, (const u8[]){0x5a, 0x5a}, 2);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0xf2, (const u8[]){0x0f}, 1);
	if (ret)
		return ret;
	ret = ams644va04_write(ctx, 0xf0, (const u8[]){0xa5, 0xa5}, 2);
	if (ret)
		return ret;

	ret = mipi_dsi_dcs_set_display_on(ctx->dsi);
	if (ret < 0)
		return ret;

	return 0;
}

static int ams644va04_send_off(struct ams644va04 *ctx)
{
	int ret;

	ret = mipi_dsi_dcs_set_display_off(ctx->dsi);
	if (ret < 0)
		return ret;
	msleep(10);
	ret = mipi_dsi_dcs_enter_sleep_mode(ctx->dsi);
	if (ret < 0)
		return ret;
	msleep(150);
	return 0;
}

/*
 * K7 downstream qcom,mdss-dsi-reset-sequence = <1 10 0 10 1 10>.  The reset line
 * is GPIO_ACTIVE_LOW, so logical 0 is the physical high (de-asserted) level.
 */
static void ams644va04_reset(struct ams644va04 *ctx)
{
	gpiod_set_value_cansleep(ctx->reset_gpio, 0);
	usleep_range(10000, 10100);
	gpiod_set_value_cansleep(ctx->reset_gpio, 1);
	usleep_range(10000, 10100);
	gpiod_set_value_cansleep(ctx->reset_gpio, 0);
	usleep_range(10000, 10100);
}

static void ams644va04_supplies_disable(struct ams644va04 *ctx, int first)
{
	int i;

	for (i = first; i >= 0; i--)
		regulator_disable(ctx->supplies[i].consumer);
}

static int ams644va04_supplies_enable(struct ams644va04 *ctx)
{
	struct device *dev = &ctx->dsi->dev;
	int i, ret;

	for (i = 0; i < ARRAY_SIZE(ams644va04_supply_names); i++) {
		ret = regulator_enable(ctx->supplies[i].consumer);
		if (ret) {
			dev_err(dev, "Failed to enable %s: %d\n",
				ams644va04_supply_names[i], ret);
			ams644va04_supplies_disable(ctx, i - 1);
			return ret;
		}
		/* Downstream vddio supply has a 20 ms post-on delay */
		if (i == 0)
			msleep(20);
	}

	return 0;
}

static int ams644va04_prepare(struct drm_panel *panel)
{
	struct ams644va04 *ctx = to_ams644va04(panel);
	struct device *dev = &ctx->dsi->dev;
	int ret;

	ret = ams644va04_supplies_enable(ctx);
	if (ret)
		return ret;

	ams644va04_reset(ctx);
	ret = ams644va04_send_on(ctx);
	if (ret) {
		dev_err(dev, "Failed to send on sequence: %d\n", ret);
		goto err_power_down;
	}

	if (ctx->bl) {
		ret = ams644va04_set_brightness(ctx, ctx->bl->props.brightness);
		if (ret) {
			dev_err(dev, "Failed to set initial brightness: %d\n", ret);
			goto err_power_down;
		}
	}

	ctx->prepared = true;
	return 0;

err_power_down:
	gpiod_set_value_cansleep(ctx->reset_gpio, 1);
	ams644va04_supplies_disable(ctx, ARRAY_SIZE(ams644va04_supply_names) - 1);
	return ret;
}

static int ams644va04_unprepare(struct drm_panel *panel)
{
	struct ams644va04 *ctx = to_ams644va04(panel);
	struct device *dev = &ctx->dsi->dev;
	int ret;

	ctx->prepared = false;
	ret = ams644va04_send_off(ctx);
	if (ret)
		dev_err(dev, "Failed to send off sequence: %d\n", ret);
	gpiod_set_value_cansleep(ctx->reset_gpio, 1);
	ams644va04_supplies_disable(ctx, ARRAY_SIZE(ams644va04_supply_names) - 1);
	return 0;
}

/*
 * Downstream K7 timing: 1080x2400 @ 60 Hz, hfp 52 / hsync 16 / hbp 200,
 * vfp 21 / vsync 2 / vbp 9.  Total is 1348 x 2432, pixel clock 196.7 MHz.
 */
static const struct drm_display_mode ams644va04_mode = {
	.clock = 196700160,
	.hdisplay = AMS644VA04_WIDTH,
	.hsync_start = AMS644VA04_WIDTH + 52,
	.hsync_end = AMS644VA04_WIDTH + 52 + 16,
	.htotal = AMS644VA04_WIDTH + 52 + 16 + 200,
	.vdisplay = AMS644VA04_HEIGHT,
	.vsync_start = AMS644VA04_HEIGHT + 21,
	.vsync_end = AMS644VA04_HEIGHT + 21 + 2,
	.vtotal = AMS644VA04_HEIGHT + 21 + 2 + 9,
	.width_mm = 67,
	.height_mm = 149,
	.type = DRM_MODE_TYPE_DRIVER | DRM_MODE_TYPE_PREFERRED,
};

static int ams644va04_get_modes(struct drm_panel *panel,
				struct drm_connector *connector)
{
	struct drm_display_mode *mode;

	mode = drm_mode_duplicate(connector->dev, &ams644va04_mode);
	if (!mode)
		return -ENOMEM;

	drm_mode_set_name(mode);
	drm_mode_probed_add(connector, mode);

	connector->display_info.width_mm = ams644va04_mode.width_mm;
	connector->display_info.height_mm = ams644va04_mode.height_mm;
	connector->display_info.bpc = 8;

	return 1;
}

static const struct drm_panel_funcs ams644va04_panel_funcs = {
	.prepare = ams644va04_prepare,
	.unprepare = ams644va04_unprepare,
	.get_modes = ams644va04_get_modes,
};

static int ams644va04_bl_update_status(struct backlight_device *bl)
{
	struct ams644va04 *ctx = bl_get_data(bl);

	if (!ctx->prepared)
		return 0;

	return ams644va04_set_brightness(ctx, bl->props.brightness);
}

static const struct backlight_ops ams644va04_bl_ops = {
	.update_status = ams644va04_bl_update_status,
};

static int ams644va04_probe(struct mipi_dsi_device *dsi)
{
	struct device *dev = &dsi->dev;
	struct backlight_properties props = {
		.type = BACKLIGHT_RAW,
		.brightness = AMS644VA04_DEFAULT_BRIGHTNESS,
		.max_brightness = AMS644VA04_MAX_BRIGHTNESS,
	};
	struct ams644va04 *ctx;
	int i, ret;

	ctx = devm_kzalloc(dev, sizeof(*ctx), GFP_KERNEL);
	if (!ctx)
		return -ENOMEM;

	ctx->supplies = devm_kcalloc(dev, ARRAY_SIZE(ams644va04_supply_names),
				     sizeof(*ctx->supplies), GFP_KERNEL);
	if (!ctx->supplies)
		return -ENOMEM;
	for (i = 0; i < ARRAY_SIZE(ams644va04_supply_names); i++)
		ctx->supplies[i].supply = ams644va04_supply_names[i];

	ret = devm_regulator_bulk_get(dev, ARRAY_SIZE(ams644va04_supply_names),
				      ctx->supplies);
	if (ret)
		return dev_err_probe(dev, ret, "Failed to get regulators\n");

	ctx->reset_gpio = devm_gpiod_get(dev, "reset", GPIOD_OUT_HIGH);
	if (IS_ERR(ctx->reset_gpio))
		return dev_err_probe(dev, PTR_ERR(ctx->reset_gpio),
				     "Failed to get reset-gpios\n");

	ctx->dsi = dsi;
	mipi_dsi_set_drvdata(dsi, ctx);

	dsi->lanes = 4;
	dsi->format = MIPI_DSI_FMT_RGB888;
	dsi->mode_flags = MIPI_DSI_MODE_VIDEO | MIPI_DSI_MODE_VIDEO_BURST;

	drm_panel_init(&ctx->panel, dev, &ams644va04_panel_funcs,
		       DRM_MODE_CONNECTOR_DSI);

	ctx->bl = devm_backlight_device_register(dev, dev_name(dev), dev, ctx,
						 &ams644va04_bl_ops, &props);
	if (IS_ERR(ctx->bl)) {
		ret = PTR_ERR(ctx->bl);
		ctx->bl = NULL;
		return dev_err_probe(dev, ret, "Failed to register backlight\n");
	}

	drm_panel_add(&ctx->panel);

	ret = mipi_dsi_attach(dsi);
	if (ret < 0) {
		drm_panel_remove(&ctx->panel);
		return dev_err_probe(dev, ret, "Failed to attach to DSI host\n");
	}

	return 0;
}

static int ams644va04_remove(struct mipi_dsi_device *dsi)
{
	struct ams644va04 *ctx = mipi_dsi_get_drvdata(dsi);
	int ret;

	ret = mipi_dsi_detach(dsi);
	if (ret < 0)
		dev_err(&dsi->dev, "Failed to detach from DSI host: %d\n", ret);
	drm_panel_remove(&ctx->panel);
	return 0;
}

static const struct of_device_id ams644va04_of_match[] = {
	{ .compatible = "samsung,ams644va04" },
	{ /* sentinel */ }
};
MODULE_DEVICE_TABLE(of, ams644va04_of_match);

static struct mipi_dsi_driver ams644va04_driver = {
	.probe = ams644va04_probe,
	.remove = ams644va04_remove,
	.driver = {
		.name = "panel-samsung-ams644va04",
		.of_match_table = ams644va04_of_match,
	},
};
module_mipi_dsi_driver(ams644va04_driver);

MODULE_DESCRIPTION("Panel driver for the Samsung AMS644VA04 AMOLED DSI panel");
MODULE_LICENSE("GPL");