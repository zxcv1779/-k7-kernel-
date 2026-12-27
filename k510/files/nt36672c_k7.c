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
#include <linux/firmware.h>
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
#define K7_NVT_MAX_PARTS	32
#define K7_NVT_FW_CHUNK		512

/* Novatek SPI framing: 0xff + 23-bit address, then R/W low address byte. */
#define K7_NVT_SPI_READ_CMD	0xff

struct k7_nvt_part {
	u32 bin_addr;
	u32 sram_addr;
	u32 size;
	u32 crc;
};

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
	char fw_name[64];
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


static u32 k7_nvt_le32(const u8 *p)
{
	return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

static void k7_nvt_put_le(u8 *p, u32 val, int n)
{
	int i;

	for (i = 0; i < n; i++)
		p[i] = (val >> (8 * i)) & 0xff;
}

/*
 * Parse the Novatek firmware header used by the K7 DTBO firmware-data blob
 * (0x22000 bytes, "NVT" marker at the end of the 0x20000-byte image area).
 * Layout matches the in-tree nt36xxx nvt_bin_header_parser().
 */
static int k7_nvt_parse_fw(struct k7_nvt_ts *ts, const u8 *fw, size_t fwsize,
			   struct k7_nvt_part *parts, int *nparts)
{
	u32 end, pos;
	int info_sec_num, ovly_sec_num, info;
	int list, total;

	if (fwsize < 0x40)
		return -EINVAL;

	end = k7_nvt_le32(fw);
	if (end < 0x30 || end > fwsize || ((end - 0x30) % 0x10)) {
		dev_err(ts->dev, "bad fw header size 0x%x (fw 0x%zx)\n", end, fwsize);
		return -EINVAL;
	}
	info_sec_num = (end - 0x30) / 0x10;
	ovly_sec_num = (fw[0x28] & 0x10) ? (fw[0x28] & 0x0f) : 0;
	total = 2 + info_sec_num + ovly_sec_num;
	if (total > K7_NVT_MAX_PARTS) {
		dev_err(ts->dev, "too many fw partitions: %d\n", total);
		return -EINVAL;
	}

	for (list = 0; list < total; list++) {
		struct k7_nvt_part *pt = &parts[list];

		if (list < 2) {
			pt->bin_addr = k7_nvt_le32(fw + list * 12);
			pt->sram_addr = k7_nvt_le32(fw + list * 12 + 4);
			pt->size = k7_nvt_le32(fw + list * 12 + 8);
			pt->crc = k7_nvt_le32(fw + 0x18 + list * 4);
		} else if (list < 2 + info_sec_num) {
			pos = 0x30 + 0x10 * (list - 2);
			pt->sram_addr = k7_nvt_le32(fw + pos);
			pt->size = k7_nvt_le32(fw + pos + 4);
			pt->bin_addr = k7_nvt_le32(fw + pos + 8);
			pt->crc = k7_nvt_le32(fw + pos + 12);
		} else {
			info = list - 2 - info_sec_num;
			pos = parts[1].bin_addr + 0x10 * info;
			if ((u64)pos + 16 > fwsize)
				return -EINVAL;
			pt->sram_addr = k7_nvt_le32(fw + pos);
			pt->size = k7_nvt_le32(fw + pos + 4);
			pt->bin_addr = k7_nvt_le32(fw + pos + 8);
			pt->crc = k7_nvt_le32(fw + pos + 12);
		}

		if ((u64)pt->bin_addr + pt->size > fwsize) {
			dev_err(ts->dev, "fw part %d out of range: 0x%x+0x%x > 0x%zx\n",
				list, pt->bin_addr, pt->size, fwsize);
			return -EINVAL;
		}
		dev_dbg(ts->dev, "fw part %d: bin=0x%x sram=0x%x size=0x%x crc=0x%x\n",
			list, pt->bin_addr, pt->sram_addr, pt->size, pt->crc);
	}
	*nparts = total;
	return 0;
}

static int k7_nvt_download_fw(struct k7_nvt_ts *ts)
{
	const struct firmware *fw;
	struct k7_nvt_part parts[K7_NVT_MAX_PARTS];
	u8 *data = NULL;
	u8 b[4], val, state = 0;
	size_t fwsize, marker = 0, len;
	u32 off;
	int i, j, ret, nparts = 0;

	ret = request_firmware_direct(&fw, ts->fw_name, ts->dev);
	if (ret) {
		dev_err(ts->dev, "request_firmware(%s) failed: %d\n", ts->fw_name, ret);
		return ret;
	}
	fwsize = fw->size;
	data = kmemdup(fw->data, fwsize, GFP_KERNEL);
	release_firmware(fw);
	if (!data)
		return -ENOMEM;

	for (i = fwsize / 4096; i > 0; i--) {
		off = i * 4096 - 3;
		if (!memcmp(data + off, "NVT", 3) || !memcmp(data + off, "MOD", 3)) {
			marker = i * 4096;
			break;
		}
	}
	if (!marker) {
		dev_err(ts->dev, "firmware has no NVT/MOD marker\n");
		ret = -EINVAL;
		goto out;
	}
	if ((u8)(data[marker - 4096] + data[marker - 4096 + 1]) != 0xff) {
		dev_err(ts->dev, "bad fw version bytes 0x%02x 0x%02x\n",
			data[marker - 4096], data[marker - 4096 + 1]);
		ret = -EINVAL;
		goto out;
	}

	ret = k7_nvt_parse_fw(ts, data, fwsize, parts, &nparts);
	if (ret)
		goto out;

	/* Reset MCU to bootloader, same sequence as nt36xxx_bootloader_reset(). */
	val = 0x69;
	ret = k7_nvt_spi_write(ts, 0x3f0fe, &val, 1);
	if (ret)
		goto out;
	msleep(35);
	val = 0;
	ret = k7_nvt_spi_write(ts, 0x3f310, &val, 1);
	if (ret)
		goto out;
	msleep(30);

	/* Phase-2 host download: write each firmware partition to SRAM. */
	for (i = 0; i < nparts; i++) {
		u32 written = 0;

		if (!parts[i].size)
			continue;
		len = (size_t)parts[i].size + 1;
		if ((u64)parts[i].bin_addr + len > fwsize) {
			dev_err(ts->dev, "fw partition %d exceeds blob\n", i);
			ret = -EINVAL;
			goto out;
		}
		while (written < len) {
			size_t chunk = min_t(size_t, K7_NVT_FW_CHUNK, len - written);

			ret = k7_nvt_spi_write(ts, parts[i].sram_addr + written,
					       data + parts[i].bin_addr + written, chunk);
			if (ret) {
				dev_err(ts->dev, "fw write part %d off %u failed: %d\n",
					i, written, ret);
				goto out;
			}
			written += chunk;
		}
	}

	/* ILM descriptor: sram addr @0x3f128, length @0x3f118, crc @0x3f100 */
	k7_nvt_put_le(b, parts[0].sram_addr, 3);
	ret = k7_nvt_spi_write(ts, 0x3f128, b, 3);
	if (!ret) {
		k7_nvt_put_le(b, parts[0].size, 3);
		ret = k7_nvt_spi_write(ts, 0x3f118, b, 3);
	}
	if (!ret) {
		k7_nvt_put_le(b, parts[0].crc, 4);
		ret = k7_nvt_spi_write(ts, 0x3f100, b, 4);
	}
	/* DLM descriptor: sram addr @0x3f12c, length @0x3f130, crc @0x3f104 */
	if (!ret) {
		k7_nvt_put_le(b, parts[1].sram_addr, 3);
		ret = k7_nvt_spi_write(ts, 0x3f12c, b, 3);
	}
	if (!ret) {
		k7_nvt_put_le(b, parts[1].size, 3);
		ret = k7_nvt_spi_write(ts, 0x3f130, b, 3);
	}
	if (!ret) {
		k7_nvt_put_le(b, parts[1].crc, 4);
		ret = k7_nvt_spi_write(ts, 0x3f104, b, 4);
	}
	if (ret)
		goto out;

	/* Enable bootloader CRC check (0x3f30e bit7). */
	ret = k7_nvt_spi_read(ts, 0x3f30e, &val, 1);
	if (ret)
		goto out;
	val |= 0x80;
	ret = k7_nvt_spi_write(ts, 0x3f30e, &val, 1);
	if (ret)
		goto out;

	/* Clear RESET_COMPLETE event, then send HOST_CMD 0xae. */
	val = 0;
	ret = k7_nvt_spi_write(ts, 0x21c60, &val, 1);
	if (ret)
		goto out;
	val = 0xae;
	ret = k7_nvt_spi_write(ts, 0x21c50, &val, 1);
	if (ret)
		goto out;

	/* Boot ready bit. */
	val = 1;
	ret = k7_nvt_spi_write(ts, 0x3f10d, &val, 1);
	if (ret)
		goto out;
	usleep_range(10000, 11000);

	/* Wait for the FW to reach INIT..NORMAL_RUN state. */
	for (i = 0; i < 50; i++) {
		u8 st[6];

		ret = k7_nvt_spi_read(ts, 0x21c60, st, sizeof(st));
		if (!ret && st[1] >= 0xa0 && st[1] <= 0xaf) {
			state = st[1];
			break;
		}
		usleep_range(10000, 11000);
	}
	if (i == 50) {
		dev_err(ts->dev, "firmware reset state timeout (last ret=%d)\n", ret);
		ret = -EBUSY;
		goto out;
	}

	/* Dump FWINO event for the log. */
	memset(b, 0, sizeof(b));
	ret = k7_nvt_spi_read(ts, 0x21c78, b, sizeof(b));
	dev_info(ts->dev, "Novatek firmware loaded: state=0x%02x fwinfo=%02x %02x %02x %02x (ret=%d)\n",
		 state, b[0], b[1], b[2], b[3], ret);
	ret = 0;
out:
	kfree(data);
	return ret;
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

	/* Our ID read leaves the MCU in bootloader: load NT36672C firmware. */
	if (ts->fw_name[0]) {
		ret = k7_nvt_download_fw(ts);
		if (ret)
			dev_warn(ts->dev, "Novatek firmware download failed: %d (touch may stay in bootloader)\n", ret);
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
	strscpy(ts->fw_name, "qcom/nt36672c.bin", sizeof(ts->fw_name));
	{
		const char *fw_name = NULL;
		if (!of_property_read_string(dev->of_node, "firmware-name", &fw_name) && fw_name)
			strscpy(ts->fw_name, fw_name, sizeof(ts->fw_name));
	}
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