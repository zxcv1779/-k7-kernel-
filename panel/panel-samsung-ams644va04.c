// SPDX-License-Identifier: GPL-2.0-only
/*
 * Samsung AMS644VA04 AMOLED DSI video mode panel driver
 *
 * 1080x2400, 4 lanes, RGB888, 60 Hz, burst video mode.
 * Found in the OPPO K7 / Reno3 Youth (PCLM50) and other OPPO SM7250 phones.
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
#include <drm/drm_probe_helper.h>

#define AMS644VA04_WIDTH		1080
#define AMS644VA04_HEIGHT		2400
#define AMS644VA04_MAX_BRIGHTNESS	0x7ff
#define AMS644VA04_DEFAULT_BRIGHTNESS	0x190

/*
 * K7 downstream dsi_panel_pwr_supply: vddio 1.8 V (20 ms settle) and
 * vdd 3.0 V, in that order.  The OEM tree routes vddio to PM8150L ldo1
 * and vdd to PM8150 ldo16.
 */
static const struct regulator_bulk_data ams644va04_supplies[] = {
	{ .supply = "vddio", .init_load_uA = 62000 },
	{ .supply = "vdd", .init_load_uA = 857000 },
};

struct ams644va04 {
	struct drm_panel panel;
	struct mipi_dsi_device *dsi;
	struct gpio_desc *reset_gpio;
	struct regulator_bulk_data *supplies;
	bool prepared;
};

static inline struct ams644va04 *to_ams644va04(struct drm_panel *panel)
{
	return container_of(panel, struct ams644va04, panel);
}

/*
 * Decoded from K7 dtbo qcom,mdss-dsi-on-command:
 *   11 (wait 20 ms), 35 00, fc 5a 5a, b0 03,
 *   ed 40 ff 08 87 a4 4a 73 e2 9f 00, fc a5 a5,
 *   f0 5a 5a, ea 48, f0 a5 a5, f0 5a 5a, b0 05, b3 07, f0 a5 a5,
 *   55 00, 53 20, f0 5a 5a, f2 0f, f0 a5 a5
 * followed by qcom,mdss-dsi-post-on-backlight: 29 (display on).
 */
static void ams644va04_send_on(struct mipi_dsi_multi_context *dsi_ctx)
{
	mipi_dsi_dcs_exit_sleep_mode_multi(dsi_ctx);
	mipi_dsi_msleep(dsi_ctx, 20);
	mipi_dsi_dcs_set_tear_on_multi(dsi_ctx, MIPI_DSI_DCS_TEAR_MODE_VBLANK);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xfc, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xb0, 0x03);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xed, 0x40, 0xff, 0x08, 0x87,
				     0xa4, 0x4a, 0x73, 0xe2, 0x9f, 0x00);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xfc, 0xa5, 0xa5);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xea, 0x48);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xf0, 0xa5, 0xa5);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xb0, 0x05);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xb3, 0x07);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xf0, 0xa5, 0xa5);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0x55, 0x00);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0x53, 0x20);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xf2, 0x0f);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xf0, 0xa5, 0xa5);
	mipi_dsi_dcs_set_display_on_multi(dsi_ctx);
}

/* K7 dtbo qcom,mdss-dsi-pre-off-command: 28 (wait 10 ms), 10 (wait 150 ms) */
static void ams644va04_send_off(struct mipi_dsi_multi_context *dsi_ctx)
{
	mipi_dsi_dcs_set_display_off_multi(dsi_ctx);
	mipi_dsi_msleep(dsi_ctx, 10);
	mipi_dsi_dcs_enter_sleep_mode_multi(dsi_ctx);
	mipi_dsi_msleep(dsi_ctx, 150);
}

/*
 * K7 dtbo qcom,mdss-dsi-reset-sequence = <1 10 0 10 1 10>.  The reset line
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

	for (i = 0; i < ARRAY_SIZE(ams644va04_supplies); i++) {
		ret = regulator_enable(ctx->supplies[i].consumer);
		if (ret) {
			dev_err(dev, "Failed to enable %s: %d\n",
				ams644va04_supplies[i].supply, ret);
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
	struct mipi_dsi_multi_context dsi_ctx = { .dsi = ctx->dsi };
	int ret;

	ret = ams644va04_supplies_enable(ctx);
	if (ret)
		return ret;

	ams644va04_reset(ctx);
	ams644va04_send_on(&dsi_ctx);
	if (dsi_ctx.accum_err) {
		ret = dsi_ctx.accum_err;
		dev_err(dev, "Failed to send on sequence: %d\n", ret);
		goto err_power_down;
	}

	if (ctx->panel.backlight) {
		ret = mipi_dsi_dcs_set_display_brightness_large(ctx->dsi,
								backlight_get_brightness(ctx->panel.backlight));
		if (ret) {
			dev_err(dev, "Failed to set initial brightness: %d\n", ret);
			goto err_power_down;
		}
	}

	ctx->prepared = true;
	return 0;

err_power_down:
	gpiod_set_value_cansleep(ctx->reset_gpio, 1);
	ams644va04_supplies_disable(ctx, ARRAY_SIZE(ams644va04_supplies) - 1);
	return ret;
}

static int ams644va04_unprepare(struct drm_panel *panel)
{
	struct ams644va04 *ctx = to_ams644va04(panel);
	struct device *dev = &ctx->dsi->dev;
	struct mipi_dsi_multi_context dsi_ctx = { .dsi = ctx->dsi };

	ctx->prepared = false;
	ams644va04_send_off(&dsi_ctx);
	if (dsi_ctx.accum_err)
		dev_err(dev, "Failed to send off sequence: %d\n", dsi_ctx.accum_err);
	gpiod_set_value_cansleep(ctx->reset_gpio, 1);
	ams644va04_supplies_disable(ctx, ARRAY_SIZE(ams644va04_supplies) - 1);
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
	.type = DRM_MODE_TYPE_DRIVER,
};

static int ams644va04_get_modes(struct drm_panel *panel,
				struct drm_connector *connector)
{
	return drm_connector_helper_get_modes_fixed(connector, &ams644va04_mode);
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

	/* 11-bit brightness, most significant byte sent first (DCS 0x51) */
	return mipi_dsi_dcs_set_display_brightness_large(ctx->dsi,
							 backlight_get_brightness(bl));
}

static const struct backlight_ops ams644va04_bl_ops = {
	.update_status = ams644va04_bl_update_status,
};

static int ams644va04_probe(struct mipi_dsi_device *dsi)
{
	struct device *dev = &dsi->dev;
	const struct backlight_properties props = {
		.type = BACKLIGHT_RAW,
		.brightness = AMS644VA04_DEFAULT_BRIGHTNESS,
		.max_brightness = AMS644VA04_MAX_BRIGHTNESS,
	};
	struct backlight_device *bl;
	struct ams644va04 *ctx;
	int ret;

	ctx = devm_drm_panel_alloc(dev, struct ams644va04, panel,
				   &ams644va04_panel_funcs,
				   DRM_MODE_CONNECTOR_DSI);
	if (IS_ERR(ctx))
		return PTR_ERR(ctx);

	ret = devm_regulator_bulk_get_const(dev, ARRAY_SIZE(ams644va04_supplies),
					    ams644va04_supplies, &ctx->supplies);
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
	/*
	 * K7 downstream: dsi_video_mode, burst_mode, force-clock-lane-hs,
	 * on-command-state = dsi_hs_mode.  Linux defaults to HS command
	 * transmission and continuous HS clock when MIPI_DSI_MODE_LPM and
	 * MIPI_DSI_MODE_CLOCK_NON_CONTINUOUS are not set.
	 */
	dsi->mode_flags = MIPI_DSI_MODE_VIDEO | MIPI_DSI_MODE_VIDEO_BURST;

	ctx->panel.prepare_prev_first = true;

	bl = devm_backlight_device_register(dev, dev_name(dev), dev, ctx,
					    &ams644va04_bl_ops, &props);
	if (IS_ERR(bl))
		return dev_err_probe(dev, PTR_ERR(bl), "Failed to register backlight\n");
	ctx->panel.backlight = bl;

	drm_panel_add(&ctx->panel);

	ret = mipi_dsi_attach(dsi);
	if (ret < 0) {
		drm_panel_remove(&ctx->panel);
		return dev_err_probe(dev, ret, "Failed to attach to DSI host\n");
	}

	return 0;
}

static void ams644va04_remove(struct mipi_dsi_device *dsi)
{
	struct ams644va04 *ctx = mipi_dsi_get_drvdata(dsi);
	int ret;

	ret = mipi_dsi_detach(dsi);
	if (ret < 0)
		dev_err(&dsi->dev, "Failed to detach from DSI host: %d\n", ret);
	drm_panel_remove(&ctx->panel);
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