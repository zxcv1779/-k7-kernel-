// SPDX-License-Identifier: GPL-2.0-only
/*
 * OPPO K7 (PCLM50) Goodix GT9886 I2C touchscreen bring-up driver for Linux 5.10.
 *
 * Stock PCLM50 DTBO facts (fragment@62, Goodix19125@5d):
 *   - controller: qupv3_se7_i2c (QUPv3 wrapper 1 SE1 @ 0x984000), 400 kHz
 *   - pins: SDA/SCL GPIO6/7 function qup11; reset GPIO8; IRQ GPIO9 falling
 *   - chip: Goodix GT9886, I2C 7-bit address 0x5d
 *   - supplies: vdd_2v8 = pm8150_l13 (~2.9 V), vcc_1v8 = pm8150a_l1
 *   - register space: 16-bit big-endian register address
 *       PID @ 0x4535 ("9886"), version @ 0x8240, event/coords @ 0x824E
 *
 * Minimal self-contained driver: I2C verify, input device registration,
 * threaded IRQ + 200 ms polling fallback, protocol-B multitouch reporting.
 */

#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/i2c.h>
#include <linux/input.h>
#include <linux/input/mt.h>
#include <linux/interrupt.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/regulator/consumer.h>
#include <linux/slab.h>
#include <linux/workqueue.h>

#define K7_GT_NAME		"k7-gt9886-touch"
#define K7_GT_MAX_FINGERS	10
#define K7_GT_MAX_X		1080
#define K7_GT_MAX_Y		2400
#define K7_GT_MAX_PRESSURE	255

#define K7_GT_REG_CMD		0x8040
#define K7_GT_REG_EVENT		0x824E
#define K7_GT_REG_VERSION	0x8240
#define K7_GT_REG_PID		0x4535
#define K7_GT_REG_PROBE		0x4100

#define K7_GT_EVENT_SIZE	(2 + 8 * K7_GT_MAX_FINGERS)

struct k7_gt9886 {
	struct i2c_client *client;
	struct device *dev;
	struct input_dev *input;
	struct gpio_desc *reset_gpio;
	struct regulator *vdd;
	int irq;
	struct mutex lock;
	struct delayed_work poll_work;
	u32 max_x;
	u32 max_y;
	u32 max_fingers;
	u32 events;
};

static int k7_gt_read(struct k7_gt9886 *ts, u16 reg, void *buf, size_t len)
{
	struct i2c_client *client = ts->client;
	u8 addr[2] = { reg >> 8, reg & 0xff };
	struct i2c_msg msgs[2] = {
		{
			.addr = client->addr,
			.flags = 0,
			.len = 2,
			.buf = addr,
		}, {
			.addr = client->addr,
			.flags = I2C_M_RD,
			.len = len,
			.buf = buf,
		},
	};
	int ret;

	ret = i2c_transfer(client->adapter, msgs, 2);
	if (ret != 2)
		return ret < 0 ? ret : -EIO;
	return 0;
}

static int k7_gt_write(struct k7_gt9886 *ts, u16 reg, const void *buf, size_t len)
{
	struct i2c_client *client = ts->client;
	u8 *tmp;
	int ret;

	tmp = kmalloc(len + 2, GFP_KERNEL);
	if (!tmp)
		return -ENOMEM;
	tmp[0] = reg >> 8;
	tmp[1] = reg & 0xff;
	memcpy(tmp + 2, buf, len);
	ret = i2c_master_send(client, tmp, len + 2);
	kfree(tmp);
	return ret == (int)(len + 2) ? 0 : (ret < 0 ? ret : -EIO);
}

static int k7_gt_reset_and_confirm(struct k7_gt9886 *ts)
{
	u8 test, pid[4];
	int retry, ret;

	for (retry = 0; retry < 3; retry++) {
		if (ts->reset_gpio) {
			gpiod_set_value_cansleep(ts->reset_gpio, 0);
			udelay(2000);
			gpiod_set_value_cansleep(ts->reset_gpio, 1);
			mdelay(5);
		}
		msleep(20);
		ret = k7_gt_read(ts, K7_GT_REG_PROBE, &test, 1);
		if (!ret) {
			msleep(75);
			break;
		}
		dev_warn(ts->dev, "K7GT: i2c probe read attempt %d failed: %d\n",
			 retry + 1, ret);
		msleep(20);
	}
	if (retry == 3)
		return -ENODEV;

	ret = k7_gt_read(ts, K7_GT_REG_PID, pid, sizeof(pid));
	if (ret) {
		dev_err(ts->dev, "K7GT: failed to read PID at 0x%04x: %d\n",
			K7_GT_REG_PID, ret);
		return ret;
	}
	dev_info(ts->dev, "K7GT: PID bytes %02x %02x %02x %02x\n",
		 pid[0], pid[1], pid[2], pid[3]);
	if (memcmp(pid, "9886", 4) && memcmp(pid, "9885", 4)) {
		dev_err(ts->dev, "K7GT: unexpected PID '%*phN' (want 9886/9885)\n",
			4, pid);
		return -ENODEV;
	}
	return 0;
}

static void k7_gt_report(struct k7_gt9886 *ts)
{
	struct input_dev *input = ts->input;
	u8 buf[K7_GT_EVENT_SIZE];
	int count, i, ret;
	int reported = 0;
	bool down[K7_GT_MAX_FINGERS] = { };
	u16 x[K7_GT_MAX_FINGERS] = { };
	u16 y[K7_GT_MAX_FINGERS] = { };
	u8 w[K7_GT_MAX_FINGERS] = { };
	u8 used = 0;

	mutex_lock(&ts->lock);
	ret = k7_gt_read(ts, K7_GT_REG_EVENT, buf, sizeof(buf));
	if (ret) {
		mutex_unlock(&ts->lock);
		return;
	}
	if (!(buf[0] & 0x80)) {
		mutex_unlock(&ts->lock);
		return;
	}

	count = buf[1] & 0x0f;
	if (count > ts->max_fingers)
		count = ts->max_fingers;
	for (i = 0; i < count; i++) {
		u8 *p = &buf[2 + i * 8];
		int id = p[0] & 0x0f;

		if (id >= K7_GT_MAX_FINGERS)
			continue;
		down[id] = true;
		x[id] = p[1] | (p[2] << 8);
		y[id] = p[3] | (p[4] << 8);
		w[id] = p[5];
		if (id + 1 > used)
			used = id + 1;
	}
	for (i = 0; i < used; i++) {
		input_mt_slot(input, i);
		input_mt_report_slot_state(input, MT_TOOL_FINGER, down[i]);
		if (down[i]) {
			input_report_abs(input, ABS_MT_POSITION_X, x[i]);
			input_report_abs(input, ABS_MT_POSITION_Y, y[i]);
			input_report_abs(input, ABS_MT_PRESSURE, w[i]);
			reported++;
		}
	}
	input_mt_sync_frame(input);
	input_sync(input);

	if (ts->events < 8 && (reported || count)) {
		ts->events++;
		dev_info(ts->dev, "K7GT: event #%u status=%02x n=%d first=%d:%d,%d w=%u\n",
			 ts->events, buf[0], count, buf[2] & 0x0f,
			 (buf[4] << 8) | buf[3], (buf[6] << 8) | buf[5], buf[7]);
	}
	mutex_unlock(&ts->lock);

	/* handshake: clear event flag */
	if (count || (buf[0] & 0x80))
		k7_gt_write(ts, K7_GT_REG_EVENT, "\0", 1);
}

static irqreturn_t k7_gt_irq_thread(int irq, void *data)
{
	struct k7_gt9886 *ts = data;

	k7_gt_report(ts);
	return IRQ_HANDLED;
}

static void k7_gt_poll(struct work_struct *work)
{
	struct k7_gt9886 *ts = container_of(work, struct k7_gt9886,
					     poll_work.work);

	k7_gt_report(ts);
	schedule_delayed_work(&ts->poll_work, msecs_to_jiffies(200));
}

static int k7_gt_probe(struct i2c_client *client,
		       const struct i2c_device_id *id)
{
	struct device *dev = &client->dev;
	struct k7_gt9886 *ts;
	int ret;

	ts = devm_kzalloc(dev, sizeof(*ts), GFP_KERNEL);
	if (!ts)
		return -ENOMEM;
	ts->client = client;
	ts->dev = dev;
	ts->max_x = K7_GT_MAX_X;
	ts->max_y = K7_GT_MAX_Y;
	ts->max_fingers = K7_GT_MAX_FINGERS;
	of_property_read_u32(dev->of_node, "touchscreen-size-x", &ts->max_x);
	of_property_read_u32(dev->of_node, "touchscreen-size-y", &ts->max_y);
	of_property_read_u32(dev->of_node, "touchscreen-max-touchpoints",
			     &ts->max_fingers);
	if (ts->max_fingers > K7_GT_MAX_FINGERS)
		ts->max_fingers = K7_GT_MAX_FINGERS;
	mutex_init(&ts->lock);

	dev_info(dev, "K7GT: probing Goodix GT9886 at 0x%02x on %s\n",
		 client->addr, dev_name(&client->adapter->dev));

	ts->vdd = devm_regulator_get_optional(dev, "vdd");
	if (!IS_ERR(ts->vdd)) {
		ret = regulator_enable(ts->vdd);
		if (ret)
			dev_warn(dev, "K7GT: vdd enable failed: %d\n", ret);
		else
			dev_info(dev, "K7GT: vdd enabled\n");
	} else if (PTR_ERR(ts->vdd) != -ENODEV) {
		ret = PTR_ERR(ts->vdd);
		dev_err(dev, "K7GT: vdd lookup failed: %d\n", ret);
		return ret;
	}

	ts->reset_gpio = devm_gpiod_get(dev, "reset", GPIOD_OUT_LOW);
	if (IS_ERR(ts->reset_gpio)) {
		dev_err(dev, "K7GT: reset gpio get failed: %ld\n",
			PTR_ERR(ts->reset_gpio));
		return PTR_ERR(ts->reset_gpio);
	}

	i2c_set_clientdata(client, ts);

	/* Give the rails a moment after enable. */
	msleep(10);
	ret = k7_gt_reset_and_confirm(ts);
	if (ret) {
		dev_err(dev, "K7GT: chip confirm failed: %d\n", ret);
		return ret;
	}
	{
		u8 ver[12];
		if (!k7_gt_read(ts, K7_GT_REG_VERSION, ver, sizeof(ver)))
			dev_info(dev, "K7GT: version %*phN\n", 12, ver);
	}

	ts->input = devm_input_allocate_device(dev);
	if (!ts->input)
		return -ENOMEM;
	ts->input->name = K7_GT_NAME;
	ts->input->id.bustype = BUS_I2C;
	ts->input->dev.parent = dev;
	input_set_abs_params(ts->input, ABS_MT_POSITION_X, 0, ts->max_x, 0, 0);
	input_set_abs_params(ts->input, ABS_MT_POSITION_Y, 0, ts->max_y, 0, 0);
	input_set_abs_params(ts->input, ABS_MT_PRESSURE, 0,
			     K7_GT_MAX_PRESSURE, 0, 0);
	input_mt_init_slots(ts->input, ts->max_fingers,
			    INPUT_MT_DIRECT | INPUT_MT_DROP_UNUSED);
	ret = input_register_device(ts->input);
	if (ret) {
		dev_err(dev, "K7GT: input_register_device failed: %d\n", ret);
		return ret;
	}

	INIT_DELAYED_WORK(&ts->poll_work, k7_gt_poll);
	ts->irq = client->irq;
	if (ts->irq > 0) {
		ret = devm_request_threaded_irq(dev, ts->irq, NULL,
						k7_gt_irq_thread,
						IRQF_ONESHOT | IRQF_TRIGGER_FALLING,
						K7_GT_NAME, ts);
		if (ret)
			dev_warn(dev, "K7GT: irq %d request failed: %d (polling only)\n",
				 ts->irq, ret);
		else
			dev_info(dev, "K7GT: irq %d registered\n", ts->irq);
	} else {
		dev_warn(dev, "K7GT: no irq, polling only\n");
	}
	schedule_delayed_work(&ts->poll_work, msecs_to_jiffies(1000));

	dev_info(dev, "K7GT: ready: %s %ux%u fingers=%u\n",
		 K7_GT_NAME, ts->max_x, ts->max_y, ts->max_fingers);
	return 0;
}

static int k7_gt_remove(struct i2c_client *client)
{
	struct k7_gt9886 *ts = i2c_get_clientdata(client);

	cancel_delayed_work_sync(&ts->poll_work);
	if (!IS_ERR_OR_NULL(ts->vdd))
		regulator_disable(ts->vdd);
	return 0;
}

static const struct i2c_device_id k7_gt_id[] = {
	{ "gt9886", 0 },
	{ }
};
MODULE_DEVICE_TABLE(i2c, k7_gt_id);

static const struct of_device_id k7_gt_of_match[] = {
	{ .compatible = "goodix,gt9886" },
	{ }
};
MODULE_DEVICE_TABLE(of, k7_gt_of_match);

static struct i2c_driver k7_gt_driver = {
	.driver = {
		.name = K7_GT_NAME,
		.of_match_table = k7_gt_of_match,
	},
	.probe = k7_gt_probe,
	.remove = k7_gt_remove,
	.id_table = k7_gt_id,
};
module_i2c_driver(k7_gt_driver);

MODULE_DESCRIPTION("OPPO K7 Goodix GT9886 I2C touchscreen bring-up driver");
MODULE_LICENSE("GPL v2");
