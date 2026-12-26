// SPDX-License-Identifier: GPL-2.0-only
/*
 * OPPO K7 (PCLM50) minimal PM7250B SMB5 charger bring-up driver for Linux 5.10.
 *
 * This is NOT the full downstream qpnp-smb5/smb5-lib stack.  It only:
 *  - binds to the PM7250B SMB5 peripheral at SPMI SID 2 (confirmed from the
 *    stock PCLM50 dtbo: qcom,pm7250b@2/qcom,qpnp-smb5, reg 0x1000..0x1600);
 *  - forces Type-C sink role, disables HVDCP/QC and the SMB watchdog;
 *  - programs USB input current limit, fast-charge current and float voltage
 *    directly through SMB5 registers;
 *  - polls the USBIN/charger status registers, exposes a read-only power_supply
 *    "usb" and "battery" so init/dmesg can show plug + charging state;
 *  - reads VBAT / USB VBUS / die temp through the PM7250B ADC5 IIO channels.
 */
#include <linux/bitops.h>
#include <linux/delay.h>
#include <linux/err.h>
#include <linux/iio/consumer.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/power_supply.h>
#include <linux/regmap.h>
#include <linux/workqueue.h>

/* SMB5 peripheral bases (from qcom smb5-reg.h) */
#define SMB5_CHGR_BASE		0x1000
#define SMB5_DCDC_BASE		0x1100
#define SMB5_BATIF_BASE		0x1200
#define SMB5_USBIN_BASE		0x1300
#define SMB5_TYPEC_BASE		0x1500
#define SMB5_MISC_BASE		0x1600

#define SMB5_PERPH_TYPE		0x04
#define SMB5_PERPH_SUBTYPE	0x05
#define SMB5_INT_RT_STS		0x10

/* CHGR */
#define CHGR_BATTERY_CHARGER_STATUS_1	(SMB5_CHGR_BASE + 0x06)
#define CHGR_BATTERY_CHARGER_STATUS_7	(SMB5_CHGR_BASE + 0x0d)
#define CHGR_CHARGING_ENABLE_CMD	(SMB5_CHGR_BASE + 0x42)
#define CHGR_CHARGING_PAUSE_CMD		(SMB5_CHGR_BASE + 0x43)
#define CHGR_CFG2			(SMB5_CHGR_BASE + 0x51)
#define CHGR_FAST_CHARGE_CURRENT_CFG	(SMB5_CHGR_BASE + 0x61)
#define CHGR_FLOAT_VOLTAGE_CFG		(SMB5_CHGR_BASE + 0x70)

/* DCDC / BATIF */
#define DCDC_POWER_PATH_STATUS		(SMB5_DCDC_BASE + 0x0b)
#define BATIF_RT_STATUS			(SMB5_BATIF_BASE + SMB5_INT_RT_STS)

/* USBIN */
#define USBIN_APSD_STATUS		(SMB5_USBIN_BASE + 0x07)
#define USBIN_APSD_RESULT_STATUS	(SMB5_USBIN_BASE + 0x08)
#define USBIN_INT_RT_STS		(SMB5_USBIN_BASE + SMB5_INT_RT_STS)
#define USBIN_CMD_IL			(SMB5_USBIN_BASE + 0x40)
#define USBIN_CMD_ICL_OVERRIDE		(SMB5_USBIN_BASE + 0x42)
#define USBIN_CMD_HVDCP_2		(SMB5_USBIN_BASE + 0x43)
#define USBIN_ADAPTER_ALLOW_CFG		(SMB5_USBIN_BASE + 0x60)
#define USBIN_OPTIONS_1_CFG		(SMB5_USBIN_BASE + 0x62)
#define USBIN_LOAD_CFG			(SMB5_USBIN_BASE + 0x65)
#define USBIN_ICL_OPTIONS		(SMB5_USBIN_BASE + 0x66)
#define USBIN_CURRENT_LIMIT_CFG		(SMB5_USBIN_BASE + 0x70)
#define USBIN_AICL_OPTIONS_CFG		(SMB5_USBIN_BASE + 0x80)

/* TYPEC */
#define TYPEC_STATE_MACHINE_STATUS	(SMB5_TYPEC_BASE + 0x09)
#define TYPEC_MISC_STATUS		(SMB5_TYPEC_BASE + 0x0b)
#define TYPEC_MODE_CFG			(SMB5_TYPEC_BASE + 0x44)

/* MISC */
#define MISC_BARK_BITE_WDOG_PET		(SMB5_MISC_BASE + 0x43)
#define MISC_WD_CFG			(SMB5_MISC_BASE + 0x51)
#define MISC_SNARL_BARK_BITE_WD_CFG	(SMB5_MISC_BASE + 0x53)

/* Bit definitions */
#define CHARGING_ENABLE_CMD_BIT		BIT(0)
#define CHARGING_PAUSE_CMD_BIT		BIT(0)
#define CHGR_CFG2_CHARGER_INHIBIT_BIT	BIT(0)

#define USBIN_SUSPEND_BIT		BIT(0)
#define USBIN_PLUGIN_RT_STS_BIT		BIT(4)
#define APSD_RESULT_SDP_BIT		BIT(0)
#define APSD_RESULT_OCP_BIT		BIT(1)
#define APSD_RESULT_CDP_BIT		BIT(2)
#define APSD_RESULT_DCP_BIT		BIT(3)
#define APSD_RESULT_FLOAT_BIT		BIT(4)
#define APSD_RESULT_QC2_BIT		BIT(5)
#define APSD_RESULT_QC3_BIT		BIT(6)

#define ICL_OVERRIDE_BIT		BIT(0)
#define ICL_OVERRIDE_AFTER_APSD_BIT	BIT(4)
#define USBIN_MODE_CHG_BIT		BIT(0)
#define HVDCP_AUTH_ALG_EN_BIT		BIT(6)
#define HVDCP_AUTONOMOUS_EN_BIT		BIT(5)
#define BC1P2_SRC_DETECT_BIT		BIT(3)
#define HVDCP_EN_BIT			BIT(2)
#define USBIN_AICL_EN_BIT		BIT(2)
#define USBIN_AICL_ADC_EN_BIT		BIT(3)
#define USBIN_ADAPTER_ALLOW_MASK	GENMASK(3, 0)

#define TYPEC_POWER_ROLE_MASK		GENMASK(2, 0)
#define TYPEC_TRY_MODE_MASK		GENMASK(4, 3)
#define TYPEC_EN_SNK_ONLY_BIT		BIT(1)

#define BATIF_BAT_THERM_OR_ID_MISSING	BIT(4)
#define BATIF_BAT_OV_BIT		BIT(2)
#define BATIF_BAT_LOW_BIT		BIT(3)

#define WD_CFG_CLEAR_MASK		(BIT(7) | BIT(6) | BIT(1))
#define WDOG_PET_BIT			BIT(0)

#define SMB5_ICL_STEP_UA		50000
#define SMB5_FCC_STEP_UA		50000
#define SMB5_FV_MIN_UV			3600000
#define SMB5_FV_STEP_UV			10000

/* Conservative bring-up defaults (uA / uV) */
#define K7_USB_ICL_SDP_UA		500000
#define K7_USB_ICL_DCP_UA		1500000
#define K7_FCC_UA			1500000
#define K7_FV_UV			4400000

struct k7_smb5 {
	struct device *dev;
	struct regmap *regmap;
	struct power_supply *usb_psy;
	struct power_supply *batt_psy;
	struct iio_channel *chan_vbat;
	struct iio_channel *chan_usb_v;
	struct iio_channel *chan_usb_i;
	struct iio_channel *chan_die;
	struct delayed_work poll_work;

	int online;
	int usb_type;
	int batt_status;
	int batt_health;
	int icl_ua;
	int usb_mv;
	int vbat_mv;
	int die_mc;

	int last_online;
	int last_usb_type;
	int last_batt_status;
	int last_icl_ua;
};

static int k7_read(struct k7_smb5 *chg, u32 reg, u32 *val)
{
	return regmap_read(chg->regmap, reg, val);
}

static int k7_update_bits(struct k7_smb5 *chg, u32 reg, u32 mask, u32 val)
{
	return regmap_update_bits(chg->regmap, reg, mask, val);
}

static int k7_write(struct k7_smb5 *chg, u32 reg, u32 val)
{
	return regmap_write(chg->regmap, reg, val);
}

static int k7_iio_read_mv(struct iio_channel *chan, int *mv)
{
	int val, ret;

	if (!chan)
		return -ENODATA;
	ret = iio_read_channel_processed(chan, &val);
	if (ret < 0)
		return ret;
	/* 5.10 ADC5 processed voltage channels report mV */
	if (val < 10000)
		val *= 1000;
	*mv = val;
	return 0;
}

static void k7_smb5_refresh(struct k7_smb5 *chg)
{
	u32 usbin_rt = 0, apsd = 0, chg_st = 0, pp = 0, batif = 0;
	u32 chg7 = 0;
	int type = POWER_SUPPLY_USB_TYPE_UNKNOWN;
	int icl_ua = 0;
	int status = POWER_SUPPLY_STATUS_DISCHARGING;
	int health = POWER_SUPPLY_HEALTH_GOOD;
	int mv;

	if (k7_read(chg, USBIN_INT_RT_STS, &usbin_rt))
		usbin_rt = 0;
	if (k7_read(chg, USBIN_APSD_RESULT_STATUS, &apsd))
		apsd = 0;
	if (k7_read(chg, CHGR_BATTERY_CHARGER_STATUS_1, &chg_st))
		chg_st = 0;
	if (k7_read(chg, DCDC_POWER_PATH_STATUS, &pp))
		pp = 0;
	if (k7_read(chg, BATIF_RT_STATUS, &batif))
		batif = 0;
	if (k7_read(chg, CHGR_BATTERY_CHARGER_STATUS_7, &chg7))
		chg7 = 0;

	chg->online = !!(usbin_rt & USBIN_PLUGIN_RT_STS_BIT);

	if (apsd & (APSD_RESULT_DCP_BIT | APSD_RESULT_FLOAT_BIT))
		type = POWER_SUPPLY_USB_TYPE_DCP;
	else if (apsd & APSD_RESULT_CDP_BIT)
		type = POWER_SUPPLY_USB_TYPE_CDP;
	else if (apsd & APSD_RESULT_SDP_BIT)
		type = POWER_SUPPLY_USB_TYPE_SDP;
	else if (apsd & (APSD_RESULT_QC2_BIT | APSD_RESULT_QC3_BIT))
		type = POWER_SUPPLY_USB_TYPE_DCP;
	chg->usb_type = type;

	if (chg->online) {
		if (type == POWER_SUPPLY_USB_TYPE_DCP ||
		    type == POWER_SUPPLY_USB_TYPE_CDP)
			icl_ua = K7_USB_ICL_DCP_UA;
		else
			icl_ua = K7_USB_ICL_SDP_UA;

		} else {
		icl_ua = 0;
	}
	/* Re-assert software ICL override every time online/type changes */
	if (chg->online && icl_ua != chg->last_icl_ua) {
		k7_update_bits(chg, CHGR_CFG2,
			       CHGR_CFG2_CHARGER_INHIBIT_BIT, 0);
		k7_update_bits(chg, USBIN_ICL_OPTIONS,
			       USBIN_MODE_CHG_BIT, USBIN_MODE_CHG_BIT);
		k7_update_bits(chg, USBIN_CMD_ICL_OVERRIDE,
			       ICL_OVERRIDE_BIT, ICL_OVERRIDE_BIT);
		k7_update_bits(chg, USBIN_LOAD_CFG,
			       ICL_OVERRIDE_AFTER_APSD_BIT,
			       ICL_OVERRIDE_AFTER_APSD_BIT);
		k7_write(chg, USBIN_CURRENT_LIMIT_CFG,
			 icl_ua / SMB5_ICL_STEP_UA);
		k7_update_bits(chg, USBIN_CMD_IL, USBIN_SUSPEND_BIT, 0);
		k7_update_bits(chg, USBIN_CMD_HVDCP_2,
			       BIT(3) | BIT(4) | BIT(5), 0);
	}
	chg->icl_ua = icl_ua;

	if (!(batif & BATIF_BAT_THERM_OR_ID_MISSING)) {
		if (batif & BATIF_BAT_OV_BIT)
			health = POWER_SUPPLY_HEALTH_OVERHEAT;
		else if (batif & (BATIF_BAT_LOW_BIT | BATIF_BAT_THERM_OR_ID_MISSING))
			health = POWER_SUPPLY_HEALTH_UNKNOWN;
	}
	if (chg7 & BIT(5))
		health = POWER_SUPPLY_HEALTH_OVERHEAT;
	else if (chg7 & BIT(4))
		health = POWER_SUPPLY_HEALTH_COLD;
	chg->batt_health = health;

	if (!chg->online) {
		status = POWER_SUPPLY_STATUS_DISCHARGING;
	} else if (batif & BATIF_BAT_THERM_OR_ID_MISSING) {
		status = POWER_SUPPLY_STATUS_NOT_CHARGING;
	} else {
		switch (chg_st & 0x7) {
		case 1: /* trickle */
		case 2: /* pre-charge */
		case 3: /* fullon */
		case 4: /* taper */
			status = POWER_SUPPLY_STATUS_CHARGING;
			break;
		case 5: /* terminate */
			status = POWER_SUPPLY_STATUS_FULL;
			break;
		case 0: /* inhibit */
		case 6: /* pause */
		case 7: /* disable */
		default:
			status = POWER_SUPPLY_STATUS_NOT_CHARGING;
			break;
		}
	}
	chg->batt_status = status;

	chg->usb_mv = 0;
	chg->vbat_mv = 0;
	chg->die_mc = 0;
	if (!k7_iio_read_mv(chg->chan_usb_v, &mv))
		chg->usb_mv = mv;
	if (!k7_iio_read_mv(chg->chan_vbat, &mv))
		chg->vbat_mv = mv;
	if (chg->chan_die && !iio_read_channel_processed(chg->chan_die, &mv))
		chg->die_mc = mv;

	if (chg->online != chg->last_online ||
	    chg->usb_type != chg->last_usb_type ||
	    chg->batt_status != chg->last_batt_status ||
	    chg->icl_ua != chg->last_icl_ua) {
		dev_info(chg->dev,
			 "state: online=%d usb_type=%d batt=%d health=%d chg_raw=%u apsd=0x%02x pp=0x%02x usbin_rt=0x%02x batif=0x%02x icl=%duA vbus=%dmV vbat=%dmV die=%dmC\n",
			 chg->online, chg->usb_type, chg->batt_status,
			 chg->batt_health, chg_st & 0x7, apsd, pp, usbin_rt,
			 batif, chg->icl_ua, chg->usb_mv, chg->vbat_mv,
			 chg->die_mc);
		chg->last_online = chg->online;
		chg->last_usb_type = chg->usb_type;
		chg->last_batt_status = chg->batt_status;
		chg->last_icl_ua = chg->icl_ua;
		if (chg->usb_psy)
			power_supply_changed(chg->usb_psy);
		if (chg->batt_psy)
			power_supply_changed(chg->batt_psy);
	}
}

static void k7_smb5_poll_work(struct work_struct *work)
{
	struct k7_smb5 *chg = container_of(to_delayed_work(work),
					   struct k7_smb5, poll_work);

	k7_smb5_refresh(chg);
	schedule_delayed_work(&chg->poll_work, msecs_to_jiffies(2000));
}

static int k7_usb_get_prop(struct power_supply *psy,
			   enum power_supply_property psp,
			   union power_supply_propval *val)
{
	struct k7_smb5 *chg = power_supply_get_drvdata(psy);

	switch (psp) {
	case POWER_SUPPLY_PROP_ONLINE:
	case POWER_SUPPLY_PROP_PRESENT:
		val->intval = chg->online;
		break;
	case POWER_SUPPLY_PROP_STATUS:
		val->intval = chg->online ? POWER_SUPPLY_STATUS_CHARGING :
					    POWER_SUPPLY_STATUS_NOT_CHARGING;
		break;
	case POWER_SUPPLY_PROP_USB_TYPE:
		val->intval = chg->usb_type;
		break;
	case POWER_SUPPLY_PROP_CURRENT_MAX:
	case POWER_SUPPLY_PROP_INPUT_CURRENT_LIMIT:
		val->intval = chg->icl_ua;
		break;
	case POWER_SUPPLY_PROP_VOLTAGE_NOW:
		if (!chg->usb_mv)
			return -ENODATA;
		val->intval = chg->usb_mv * 1000;
		break;
	default:
		return -EINVAL;
	}
	return 0;
}

static int k7_batt_get_prop(struct power_supply *psy,
			    enum power_supply_property psp,
			    union power_supply_propval *val)
{
	struct k7_smb5 *chg = power_supply_get_drvdata(psy);

	switch (psp) {
	case POWER_SUPPLY_PROP_STATUS:
		val->intval = chg->batt_status;
		break;
	case POWER_SUPPLY_PROP_PRESENT:
		val->intval = chg->online || chg->vbat_mv > 0;
		break;
	case POWER_SUPPLY_PROP_HEALTH:
		val->intval = chg->batt_health;
		break;
	case POWER_SUPPLY_PROP_VOLTAGE_NOW:
		if (!chg->vbat_mv)
			return -ENODATA;
		val->intval = chg->vbat_mv * 1000;
		break;
	case POWER_SUPPLY_PROP_TECHNOLOGY:
		val->intval = POWER_SUPPLY_TECHNOLOGY_LION;
		break;
	default:
		return -EINVAL;
	}
	return 0;
}

static enum power_supply_property k7_usb_props[] = {
	POWER_SUPPLY_PROP_ONLINE,
	POWER_SUPPLY_PROP_PRESENT,
	POWER_SUPPLY_PROP_STATUS,
	POWER_SUPPLY_PROP_USB_TYPE,
	POWER_SUPPLY_PROP_CURRENT_MAX,
	POWER_SUPPLY_PROP_INPUT_CURRENT_LIMIT,
	POWER_SUPPLY_PROP_VOLTAGE_NOW,
};

static enum power_supply_property k7_batt_props[] = {
	POWER_SUPPLY_PROP_STATUS,
	POWER_SUPPLY_PROP_PRESENT,
	POWER_SUPPLY_PROP_HEALTH,
	POWER_SUPPLY_PROP_VOLTAGE_NOW,
	POWER_SUPPLY_PROP_TECHNOLOGY,
};

static const enum power_supply_usb_type k7_usb_types[] = {
	POWER_SUPPLY_USB_TYPE_UNKNOWN,
	POWER_SUPPLY_USB_TYPE_SDP,
	POWER_SUPPLY_USB_TYPE_DCP,
	POWER_SUPPLY_USB_TYPE_CDP,
};

static struct power_supply_desc k7_usb_desc = {
	.name = "k7-usb",
	.type = POWER_SUPPLY_TYPE_USB,
	.usb_types = k7_usb_types,
	.num_usb_types = ARRAY_SIZE(k7_usb_types),
	.properties = k7_usb_props,
	.num_properties = ARRAY_SIZE(k7_usb_props),
	.get_property = k7_usb_get_prop,
};

static struct power_supply_desc k7_batt_desc = {
	.name = "k7-battery",
	.type = POWER_SUPPLY_TYPE_BATTERY,
	.properties = k7_batt_props,
	.num_properties = ARRAY_SIZE(k7_batt_props),
	.get_property = k7_batt_get_prop,
};

static struct iio_channel *k7_get_iio(struct k7_smb5 *chg, const char *name)
{
	struct iio_channel *chan;

	chan = devm_iio_channel_get(chg->dev, name);
	if (IS_ERR(chan)) {
		if (PTR_ERR(chan) == -EPROBE_DEFER)
			return chan;
		dev_info(chg->dev, "iio channel %s unavailable (%ld)\n",
			 name, PTR_ERR(chan));
		return NULL;
	}
	return chan;
}

static int k7_smb5_hw_init(struct k7_smb5 *chg)
{
	u32 v = 0;
	int ret;

	/* Log the raw identity/status registers first (works even if writes fail) */
	k7_read(chg, SMB5_PERPH_TYPE, &v);
	dev_info(chg->dev, "SMB5 type=0x%02x", v);
	k7_read(chg, SMB5_PERPH_SUBTYPE, &v);
	dev_info(chg->dev, "SMB5 subtype=0x%02x", v);
	k7_read(chg, CHGR_BATTERY_CHARGER_STATUS_1, &v);
	dev_info(chg->dev, "SMB5 charger status1=0x%02x (state=%u)",
		 v, v & 0x7);
	k7_read(chg, DCDC_POWER_PATH_STATUS, &v);
	dev_info(chg->dev, "SMB5 power_path=0x%02x", v);
	k7_read(chg, USBIN_INT_RT_STS, &v);
	dev_info(chg->dev, "SMB5 usbin_rt_sts=0x%02x (plugin=%u)",
		 v, !!(v & USBIN_PLUGIN_RT_STS_BIT));
	k7_read(chg, USBIN_APSD_RESULT_STATUS, &v);
	dev_info(chg->dev, "SMB5 apsd_result=0x%02x", v);
	k7_read(chg, TYPEC_MISC_STATUS, &v);
	dev_info(chg->dev, "SMB5 typec_misc=0x%02x", v);
	k7_read(chg, BATIF_RT_STATUS, &v);
	dev_info(chg->dev, "SMB5 batif_rt_sts=0x%02x", v);

	/* Stop/pet SMB watchdog so unattended bring-up cannot pause charging */
	k7_update_bits(chg, MISC_BARK_BITE_WDOG_PET, WDOG_PET_BIT,
		       WDOG_PET_BIT);
	k7_update_bits(chg, MISC_WD_CFG, WD_CFG_CLEAR_MASK, 0);

	/* Clear charger inhibit and any stale pause */
	k7_update_bits(chg, CHGR_CFG2, CHGR_CFG2_CHARGER_INHIBIT_BIT, 0);
	k7_write(chg, CHGR_CHARGING_PAUSE_CMD, 0);

	/* Type-C: force sink-only (UFP), no Try.SNK toggling */
	ret = k7_update_bits(chg, TYPEC_MODE_CFG,
			     TYPEC_POWER_ROLE_MASK | TYPEC_TRY_MODE_MASK,
			     TYPEC_EN_SNK_ONLY_BIT);
	if (ret)
		return ret;
	msleep(20);

	/* USBIN: 5V only, APSD/BC1.2 detection on, HVDCP/QC off */
	k7_update_bits(chg, USBIN_ADAPTER_ALLOW_CFG,
		       USBIN_ADAPTER_ALLOW_MASK, 0);
	k7_update_bits(chg, USBIN_OPTIONS_1_CFG,
		       HVDCP_AUTH_ALG_EN_BIT | HVDCP_AUTONOMOUS_EN_BIT |
		       HVDCP_EN_BIT | BC1P2_SRC_DETECT_BIT,
		       BC1P2_SRC_DETECT_BIT);
	k7_write(chg, USBIN_CMD_HVDCP_2, BIT(3)); /* FORCE_5V */

	/* Software ICL override, AICL enabled, resume USBIN */
	k7_update_bits(chg, USBIN_ICL_OPTIONS, USBIN_MODE_CHG_BIT,
		       USBIN_MODE_CHG_BIT);
	k7_update_bits(chg, USBIN_CMD_ICL_OVERRIDE, ICL_OVERRIDE_BIT,
		       ICL_OVERRIDE_BIT);
	k7_update_bits(chg, USBIN_LOAD_CFG, ICL_OVERRIDE_AFTER_APSD_BIT,
		       ICL_OVERRIDE_AFTER_APSD_BIT);
	k7_update_bits(chg, USBIN_AICL_OPTIONS_CFG,
		       USBIN_AICL_EN_BIT | USBIN_AICL_ADC_EN_BIT,
		       USBIN_AICL_EN_BIT | USBIN_AICL_ADC_EN_BIT);
	k7_update_bits(chg, USBIN_CMD_IL, USBIN_SUSPEND_BIT, 0);

	/* Analog charging profile: 4.40V float, 1.5A fast charge */
	k7_write(chg, CHGR_FLOAT_VOLTAGE_CFG,
		 (K7_FV_UV - SMB5_FV_MIN_UV) / SMB5_FV_STEP_UV);
	k7_write(chg, CHGR_FAST_CHARGE_CURRENT_CFG,
		 K7_FCC_UA / SMB5_FCC_STEP_UA);

	/* Safe initial input limit (500 mA); poll raises to 1.5A on DCP/CDP */
	k7_write(chg, USBIN_CURRENT_LIMIT_CFG,
		 K7_USB_ICL_SDP_UA / SMB5_ICL_STEP_UA);
	chg->last_icl_ua = -1;

	/* Enable charging */
	ret = k7_update_bits(chg, CHGR_CHARGING_ENABLE_CMD,
			     CHARGING_ENABLE_CMD_BIT, CHARGING_ENABLE_CMD_BIT);
	if (ret)
		return ret;

	dev_info(chg->dev,
		 "SMB5 minimal charger armed: float=%duV fcc=%duA icl=%duA\n",
		 K7_FV_UV, K7_FCC_UA, K7_USB_ICL_SDP_UA);
	return 0;
}

static int k7_smb5_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct power_supply_config usb_cfg = {};
	struct power_supply_config batt_cfg = {};
	struct k7_smb5 *chg;
	struct regmap *regmap;
	int ret;

	regmap = dev_get_regmap(dev->parent, NULL);
	if (!regmap) {
		dev_err(dev, "no parent SPMI regmap\n");
		return -ENODEV;
	}

	chg = devm_kzalloc(dev, sizeof(*chg), GFP_KERNEL);
	if (!chg)
		return -ENOMEM;

	chg->dev = dev;
	chg->regmap = regmap;
	chg->last_online = -1;
	chg->last_usb_type = -1;
	chg->last_batt_status = -1;
	chg->last_icl_ua = -1;
	platform_set_drvdata(pdev, chg);

	chg->chan_vbat = k7_get_iio(chg, "vbat");
	if (IS_ERR(chg->chan_vbat))
		return PTR_ERR(chg->chan_vbat);
	chg->chan_usb_v = k7_get_iio(chg, "usb_v");
	if (IS_ERR(chg->chan_usb_v))
		return PTR_ERR(chg->chan_usb_v);
	chg->chan_usb_i = k7_get_iio(chg, "usb_i");
	if (IS_ERR(chg->chan_usb_i))
		return PTR_ERR(chg->chan_usb_i);
	chg->chan_die = k7_get_iio(chg, "die_temp");
	if (IS_ERR(chg->chan_die))
		return PTR_ERR(chg->chan_die);

	ret = k7_smb5_hw_init(chg);
	if (ret) {
		dev_err(dev, "SMB5 hw init failed: %d\n", ret);
		return ret;
	}

	usb_cfg.of_node = dev->of_node;
	usb_cfg.drv_data = chg;
	chg->usb_psy = devm_power_supply_register(dev, &k7_usb_desc, &usb_cfg);
	if (IS_ERR(chg->usb_psy)) {
		dev_err(dev, "failed to register usb power_supply: %ld\n",
			PTR_ERR(chg->usb_psy));
		return PTR_ERR(chg->usb_psy);
	}

	batt_cfg.of_node = dev->of_node;
	batt_cfg.drv_data = chg;
	chg->batt_psy = devm_power_supply_register(dev, &k7_batt_desc,
						   &batt_cfg);
	if (IS_ERR(chg->batt_psy)) {
		dev_err(dev, "failed to register battery power_supply: %ld\n",
			PTR_ERR(chg->batt_psy));
		return PTR_ERR(chg->batt_psy);
	}

	INIT_DELAYED_WORK(&chg->poll_work, k7_smb5_poll_work);
	k7_smb5_refresh(chg);
	schedule_delayed_work(&chg->poll_work, msecs_to_jiffies(2000));
	dev_info(dev, "K7 minimal SMB5 charger probed\n");
	return 0;
}

static int k7_smb5_remove(struct platform_device *pdev)
{
	struct k7_smb5 *chg = platform_get_drvdata(pdev);

	cancel_delayed_work_sync(&chg->poll_work);
	return 0;
}

static const struct of_device_id k7_smb5_of_match[] = {
	{ .compatible = "k7,qpnp-smb5-min" },
	{ }
};
MODULE_DEVICE_TABLE(of, k7_smb5_of_match);

static struct platform_driver k7_smb5_driver = {
	.driver = {
		.name = "k7-smb5-charger",
		.of_match_table = k7_smb5_of_match,
	},
	.probe = k7_smb5_probe,
	.remove = k7_smb5_remove,
};
module_platform_driver(k7_smb5_driver);

MODULE_DESCRIPTION("OPPO K7 PM7250B SMB5 minimal charger bring-up");
MODULE_LICENSE("GPL v2");