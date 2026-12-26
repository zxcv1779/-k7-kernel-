// SPDX-License-Identifier: GPL-2.0-only
/*
 * OPPO K7 (PCLM50) Novatek NF_NT36672C SPI touchscreen bring-up driver
 * for Linux 5.10.
 *
 * Hardware facts taken from the stock PCLM50 dtbo:
 *   - Novatek NF_NT36672C, SPI max 12 MHz, 16 TX x 36 RX, 1080 x 2400
 *   - SPI controller qupv3_se7_spi (QUPv3 wrapper 1 SE1, 0x984000)
 *   - SPI MOSI/MISO/CLK on GPIO6/7/8 (TLMM function qup11)
 *   - chip select GPIO9, reset GPIO4, IRQ GPIO5 (active low)
 *
 * This is intentionally small and self contained (not the full downstream
 * nt36xxx stack): it resets the chip, reads the Novatek chip ID, registers
 * a Type-B multitouch input device, and decodes the 66-byte Novatek touch
 * packet in a threaded IRQ plus a low-rate polling fallback.  The same
 * packet layout is used by the in-tree nt36xxx driver (NT36672A map,
 * event buffer 0x21C00).
 */

#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/input.h>
#include <linux/input/mt.h>
#include <linux/input/touchscreen.h>
#include <linux/interrupt.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/slab.h>
#include <linux/spi/spi.h>
#include <linux/workqueue.h>

#define K7_NVT_NAME		"k7-novatek-touch"
#define K7_NVT_EVENT_ADDR	0x21C00
#define K7_NVT_POINT_LEN	66
#define K7_NVT_MAX_FINGERS	10
#define K7_NVT_MAX_X		1080
#define K7_NVT_MAX_Y		2400
#define K7_NVT_MAX_PRESSURE	1000

/* Novatek SPI framing: 0xff + 23-bit address, then R/W low address byte. */
#define K7_NVT_SPI_READ_CMD	0xff

struct k7_nvt_ts {
	struct spi_device *spi;
	struct device *dev;
	struct input_dev *input;
	struct gpio_desc *reset_gpio;
	struct gpio_desc *cs_gpio;
	int irq;
	struct touchscreen_properties prop;
	struct mutex lock;
	struct delayed_work poll_work;
	bool suspended;
	bool seen_by_irq;
};

static int k7_nvt_spi_read(struct k7_nvt_ts *ts, u32 addr, void *buf, size_t len)
{
	struct spi_message msg;
	struct spi_transfer xfer = { };
	size_t total = 4 + len;
	u8 *tx, *rx;
	int ret;

	if (len > 0x1000)
		return -EINVAL;

	tx = kzalloc(total, GFP_KERNEL);
	rx = kzalloc(total, GFP_KERNEL);
	if (!tx || !rx) {
		kfree(tx);
		kfree(rx);
		return -ENOMEM;
	}

	tx[0] = K7_NVT_SPI_READ_CMD;
	tx[1] = (addr >> 15) & 0xff;
	tx[2] = (addr >> 7) & 0xff;
	tx[3] = addr & 0x7f;

	xfer.tx_buf = tx;
	xfer.rx_buf = rx;
	xfer.len = total;
	spi_message_init(&msg);
	spi_message_add_tail(&xfer, &msg);

	if (ts->cs_gpio)
		gpiod_set_value_cansleep(ts->cs_gpio, 1);
	ret = spi_sync(ts->spi, &msg);
	if (ts->cs_gpio)
		gpiod_set_value_cansleep(ts->cs_gpio, 0);

	if (!ret && buf && len)
		memcpy(buf, rx + 4, len);

	kfree(tx);
	kfree(rx);
	return ret;
}

static int k7_nvt_spi_write(struct k7_nvt_ts *ts, u32 addr,
			    const void *buf, size_t len)
{
	struct spi_message msg;
	struct spi_transfer xfer = { };
	u8 *tx;
	int ret;

	tx = kzalloc(4 + len, GFP_KERNEL);
	if (!tx)
		return -ENOMEM;

	tx[0] = K7_NVT_SPI_READ_CMD;
	tx[1] = (addr >> 15) & 0xff;
	tx[2] = (addr >> 7) & 0xff;
	tx[3] = (addr & 0x7f) | 0x80;
	memcpy(tx + 4, buf, len);

	xfer.tx_buf = tx;
	xfer.len = 4 + len;
	spi_message_init(&msg);
	spi_message_add_tail(&xfer, &msg);

	if (ts->cs_gpio)
		gpiod_set_value_cansleep(ts->cs_gpio, 1);
	ret = spi_sync(ts->spi, &msg);
	if (ts->cs_gpio)
		gpiod_set_value_cansleep(ts->cs_gpio, 0);

	kfree(tx);
	return ret;
}

static void k7_nvt_report(struct k7_nvt_ts *ts)
{
	u8 point[K7_NVT_POINT_LEN] = { 0 };
	struct input_dev *input = ts->input;
	int i, ret, finger_cnt = 0;

	ret = k7_nvt_spi_read(ts, K7_NVT_EVENT_ADDR, point, sizeof(point));
	if (ret < 0) {
		dev_err_ratelimited(ts->dev, "touch packet read failed: %d\n", ret);
		return;
	}

	/* Novatek watchdog / ESD markers: do not feed them as coordinates. */
	for (i = 0; i < 7; i++) {
		if (point[i] != 0xfd && point[i] != 0xfe && point[i] != 0x77)
			break;
	}
	if (i == 7) {
		dev_warn_ratelimited(ts->dev,
				     "Novatek watchdog/ESD marker: %02x %02x %02x %02x %02x %02x %02x\n",
				     point[0], point[1], point[2], point[3],
				     point[4], point[5], point[6]);
		return;
	}

	for (i = 0; i < K7_NVT_MAX_FINGERS; i++) {
		unsigned int ppos = 6 * i + 1;
		u8 id = point[ppos] >> 3;
		u8 type = point[ppos] & 0x07;
		unsigned int x, y, z, tm;

		if (id == 0 || id > K7_NVT_MAX_FINGERS)
			continue;
		if (type != 0x01 && type != 0x02)
			continue;

		x = (point[ppos + 1] << 4) | (point[ppos + 3] >> 4);
		y = (point[ppos + 2] << 4) | (point[ppos + 3] & 0x0f);
		if (x >= K7_NVT_MAX_X || y >= K7_NVT_MAX_Y)
			continue;

		tm = point[ppos + 4];
		if (!tm)
			tm = 1;
		z = point[ppos + 5];
		if (i < 2) {
			z |= point[i + 63] << 8;
			if (z > K7_NVT_MAX_PRESSURE)
				z = K7_NVT_MAX_PRESSURE;
		}
		if (!z)
			z = 1;

		input_mt_slot(input, id - 1);
		input_mt_report_slot_state(input, MT_TOOL_FINGER, true);
		touchscreen_report_pos(input, &ts->prop, x, y, true);
		input_report_abs(input, ABS_MT_TOUCH_MAJOR, tm);
		input_report_abs(input, ABS_MT_PRESSURE, z);
		finger_cnt++;

		if (finger_cnt <= 2)
			dev_info_ratelimited(ts->dev,
					     "touch slot=%u x=%u y=%u z=%u tm=%u\n",
					     id, x, y, z, tm);
	}

	input_mt_sync_frame(input);
	input_sync(input);
}

static irqreturn_t k7_nvt_irq(int irq, void *data)
{
	struct k7_nvt_ts *ts = data;

	ts->seen_by_irq = true;
	mutex_lock(&ts->lock);
	if (!ts->suspended)
		k7_nvt_report(ts);
	mutex_unlock(&ts->lock);
	return IRQ_HANDLED;
}

static void k7_nvt_poll_work(struct work_struct *work)
{
	struct k7_nvt_ts *ts = container_of(to_delayed_work(work),
					    struct k7_nvt_ts, poll_work);

	mutex_lock(&ts->lock);
	if (!ts->suspended)
		k7_nvt_report(ts);
	mutex_unlock(&ts->lock);

	schedule_delayed_work(&ts->poll_work, msecs_to_jiffies(200));
}

static int k7_nvt_init_chip(struct k7_nvt_ts *ts)
{
	u8 id[16] = { 0 };
	u8 cmd;
	int ret, i;

	/* Reset pulse (reset-gpio is active low in DT). */
	gpiod_set_value_cansleep(ts->reset_gpio, 1);
	msleep(10);
	gpiod_set_value_cansleep(ts->reset_gpio, 0);
	msleep(50);

	/* Same bring-up sequence the nt36xxx driver uses to reach the ID area. */
	cmd = 0x5a;
	ret = k7_nvt_spi_write(ts, 0x7fff80, &cmd, 1);
	if (ret) {
		dev_err(ts->dev, "Novatek idle-reset write failed: %d\n", ret);
		return ret;
	}
	msleep(45);

	cmd = 0x69;
	ret = k7_nvt_spi_write(ts, 0x3f0fe, &cmd, 1);
	if (ret) {
		dev_err(ts->dev, "Novatek bootloader-reset write failed: %d\n", ret);
		return ret;
	}
	msleep(35);

	cmd = 0x00;
	ret = k7_nvt_spi_write(ts, 0x3f310, &cmd, 1);
	if (ret) {
		dev_err(ts->dev, "Novatek SPI-fast-off write failed: %d\n", ret);
		return ret;
	}
	msleep(5);

	for (i = 0; i < 5; i++) {
		ret = k7_nvt_spi_read(ts, 0x1f64e, id, 11);
		if (!ret)
			break;
		msleep(20);
	}

	if (ret) {
		dev_err(ts->dev, "Novatek chip ID read failed: %d\n", ret);
	} else {
		dev_info(ts->dev,
			 "Novatek ID raw: %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x\n",
			 id[0], id[1], id[2], id[3], id[4], id[5],
			 id[6], id[7], id[8], id[9], id[10]);
		if (id[1] == 0x0a && id[4] == 0x72 && id[5] == 0x66 && id[6] == 0x03)
			dev_info(ts->dev, "Novatek chip ID matches NT36672A/C family\n");
		else
			dev_warn(ts->dev, "Novatek chip ID is not the expected 72 66 03 family\n");
	}

	/* Snapshot the event buffer: all-zero is normal when no finger is down. */
	memset(id, 0, sizeof(id));
	ret = k7_nvt_spi_read(ts, K7_NVT_EVENT_ADDR, id, sizeof(id));
	if (!ret) {
		dev_info(ts->dev,
			 "Novatek event buf snapshot: %02x %02x %02x %02x %02x %02x %02x %02x\n",
			 id[0], id[1], id[2], id[3], id[4], id[5], id[6], id[7]);
	} else {
		dev_warn(ts->dev, "Novatek event buf read failed: %d\n", ret);
	}

	return 0;
}

static int k7_nvt_probe(struct spi_device *spi)
{
	struct device *dev = &spi->dev;
	struct k7_nvt_ts *ts;
	int ret;

	ts = devm_kzalloc(dev, sizeof(*ts), GFP_KERNEL);
	if (!ts)
		return -ENOMEM;

	ts->spi = spi;
	ts->dev = dev;
	ts->irq = spi->irq;
	mutex_init(&ts->lock);
	spi_set_drvdata(spi, ts);

	/* Use GPIO9 as a manual chip select: the GENI driver has no GPIO-CS mode. */
	spi->mode = SPI_MODE_0;
	spi->bits_per_word = 8;
	ret = spi_setup(spi);
	if (ret) {
		dev_err(dev, "spi_setup failed: %d\n", ret);
		return ret;
	}
	ts->cs_gpio = spi->cs_gpiod;
	if (!ts->cs_gpio)
		dev_warn(dev, "no cs-gpios entry, relying on controller CS\n");
	/* Stop SPI core / GENI from touching the muxed-GPIO CS pin. */
	spi->mode |= SPI_NO_CS;

	ts->reset_gpio = devm_gpiod_get(dev, "reset", GPIOD_OUT_HIGH);
	if (IS_ERR(ts->reset_gpio)) {
		ret = PTR_ERR(ts->reset_gpio);
		dev_err(dev, "reset-gpios missing/invalid: %d\n", ret);
		return ret;
	}

	if (ts->irq <= 0) {
		dev_warn(dev, "no touch IRQ in DT, polling-only mode\n");
		ts->irq = 0;
	}

	ret = k7_nvt_init_chip(ts);
	if (ret) {
		dev_err(dev, "Novatek init failed: %d (continuing with polling)\n", ret);
	}

	ts->input = devm_input_allocate_device(dev);
	if (!ts->input)
		return -ENOMEM;

	ts->input->name = K7_NVT_NAME;
	ts->input->phys = "k7-novatek-spi/input0";
	ts->input->id.bustype = BUS_SPI;
	ts->input->dev.parent = dev;

	input_set_abs_params(ts->input, ABS_MT_POSITION_X, 0, K7_NVT_MAX_X - 1, 0, 0);
	input_set_abs_params(ts->input, ABS_MT_POSITION_Y, 0, K7_NVT_MAX_Y - 1, 0, 0);
	input_set_abs_params(ts->input, ABS_MT_PRESSURE, 0, K7_NVT_MAX_PRESSURE, 0, 0);
	input_set_abs_params(ts->input, ABS_MT_TOUCH_MAJOR, 0, 255, 0, 0);
	touchscreen_parse_properties(ts->input, true, &ts->prop);

	ret = input_mt_init_slots(ts->input, K7_NVT_MAX_FINGERS,
				  INPUT_MT_DIRECT | INPUT_MT_DROP_UNUSED);
	if (ret) {
		dev_err(dev, "input_mt_init_slots failed: %d\n", ret);
		return ret;
	}

	ret = input_register_device(ts->input);
	if (ret) {
		dev_err(dev, "input_register_device failed: %d\n", ret);
		return ret;
	}

	if (ts->irq > 0) {
		ret = devm_request_threaded_irq(dev, ts->irq, NULL, k7_nvt_irq,
						IRQF_ONESHOT | IRQF_TRIGGER_FALLING,
						K7_NVT_NAME, ts);
		if (ret) {
			dev_warn(dev, "request_threaded_irq(%d) failed: %d, polling only\n",
				 ts->irq, ret);
			ts->irq = 0;
		}
	}

	INIT_DELAYED_WORK(&ts->poll_work, k7_nvt_poll_work);
	schedule_delayed_work(&ts->poll_work, msecs_to_jiffies(1000));

	dev_info(dev,
		 "K7 Novatek NT36672C touch ready: spi=%s, max=%dHz, irq=%d, name=%s\n",
		 dev_name(dev), spi->max_speed_hz, ts->irq, K7_NVT_NAME);
	return 0;
}

static int k7_nvt_remove(struct spi_device *spi)
{
	struct k7_nvt_ts *ts = spi_get_drvdata(spi);

	cancel_delayed_work_sync(&ts->poll_work);
	return 0;
}

static const struct of_device_id k7_nvt_of_match[] = {
	{ .compatible = "novatek,nf_nt36672c" },
	{ }
};
MODULE_DEVICE_TABLE(of, k7_nvt_of_match);

static const struct spi_device_id k7_nvt_spi_id[] = {
	{ "nf_nt36672c", 0 },
	{ }
};
MODULE_DEVICE_TABLE(spi, k7_nvt_spi_id);

static struct spi_driver k7_nvt_driver = {
	.driver = {
		.name = K7_NVT_NAME,
		.of_match_table = k7_nvt_of_match,
	},
	.probe = k7_nvt_probe,
	.remove = k7_nvt_remove,
	.id_table = k7_nvt_spi_id,
};
module_spi_driver(k7_nvt_driver);

MODULE_DESCRIPTION("OPPO K7 Novatek NF_NT36672C SPI touchscreen bring-up");
MODULE_LICENSE("GPL v2");