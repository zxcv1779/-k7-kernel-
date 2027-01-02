#!/usr/bin/env python3
"""Apply OPPO K7 (SM7250/lito) support on top of a pristine Linux 5.10.276 tree.

Usage: python3 k510/apply.py <kernel_tree>
The SM7250 GCC and TLMM drivers are pulled from the sm7250-mainline 7.3 fork
(pinned commit), then minimally downgraded to the 5.10 clock/pinctrl APIs.
Everything else is applied in-tree by exact string replacements/whole files.
"""
import os
import re
import sys
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(BASE, "files")
SRC_SHA = "9272a06bfd3f2bb5eb952b41c70f0686a340e897"
RAW = "https://raw.githubusercontent.com/sm7250-mainline/linux_kernel/" + SRC_SHA


def edit(root, rel, old, new):
    p = os.path.join(root, rel)
    s = open(p, encoding="utf-8").read()
    if old not in s:
        if new in s:
            return  # already applied
        raise SystemExit("anchor not found in %s: %r" % (rel, old[:70]))
    open(p, "w", encoding="utf-8").write(s.replace(old, new, 1))


def fetch(rel):
    url = RAW + "/" + rel
    print("fetch", url)
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read().decode("utf-8")


def drop_block(s, start_marker):
    i = s.index(start_marker)
    j = s.index("};", i) + 3
    return s[:i] + s[j:]


def main():
    root = sys.argv[1]

    # ---------------------------------------------------------------- new files
    for rel in ("arch/arm64/boot/dts/qcom/sm7250.dtsi",
                "arch/arm64/boot/dts/qcom/sm7250-oppo-pclm50.dts",
                "arch/arm64/boot/dts/qcom/sm7250-oppo-pclm50-gpu.dts"):
        name = rel.rsplit("/", 1)[1]
        open(os.path.join(root, rel), "w", encoding="utf-8").write(
            open(os.path.join(FILES, name), encoding="utf-8").read())
    edit(root, "arch/arm64/boot/dts/qcom/Makefile",
         "dtb-$(CONFIG_ARCH_QCOM)\t+= sm8250-mtp.dtb\n",
         "dtb-$(CONFIG_ARCH_QCOM)\t+= sm8250-mtp.dtb\n"
         "dtb-$(CONFIG_ARCH_QCOM)\t+= sm7250-oppo-pclm50.dtb\n"
         "dtb-$(CONFIG_ARCH_QCOM)\t+= sm7250-oppo-pclm50-gpu.dtb\n")

    # K7 minimal PM7250B SMB5 charger bring-up driver (always built-in)
    open(os.path.join(root, "drivers/power/supply/qcom_smb5_k7.c"), "w", encoding="utf-8").write(
        open(os.path.join(FILES, "qcom_smb5_k7.c"), encoding="utf-8").read())
    edit(root, "drivers/power/supply/Makefile",
         "obj-$(CONFIG_CHARGER_QCOM_SMBB)\t+= qcom_smbb.o\n",
         "obj-$(CONFIG_CHARGER_QCOM_SMBB)\t+= qcom_smbb.o\nobj-y\t\t\t\t+= qcom_smb5_k7.o\n")

    # K7 Goodix GT9886 I2C touchscreen bring-up driver (always built-in)
    open(os.path.join(root, "drivers/input/touchscreen/gt9886_k7.c"), "w", encoding="utf-8").write(
        open(os.path.join(FILES, "gt9886_k7.c"), encoding="utf-8").read())
    edit(root, "drivers/input/touchscreen/Makefile",
         "obj-$(CONFIG_TOUCHSCREEN_ZINITIX)\t+= zinitix.o\n",
         "obj-$(CONFIG_TOUCHSCREEN_ZINITIX)\t+= zinitix.o\nobj-y\t\t\t\t+= gt9886_k7.o\n")

    os.makedirs(os.path.join(root, "include/dt-bindings/clock"), exist_ok=True)
    for dst, srcf in (
        ("include/dt-bindings/clock/qcom,sm7250-gcc.h", "qcom,sm7250-gcc.h"),
        ("include/dt-bindings/clock/qcom,gpucc-sm7250.h", "qcom,gpucc-sm7250.h"),
        ("drivers/clk/qcom/gpucc-sm7250.c", "gpucc-sm7250.c"),
    ):
        open(os.path.join(root, dst), "w", encoding="utf-8").write(
            open(os.path.join(FILES, srcf), encoding="utf-8").read())

    # ------------------------------------------------- gcc-sm7250 (7.3 -> 5.10)
    gcc = fetch("drivers/clk/qcom/gcc-sm7250.c")
    gcc = drop_block(gcc, "static const struct clk_rcg_dfs_data gcc_sm7250_dfs_clocks[] = {")
    gcc = drop_block(gcc, "static const struct qcom_cc_driver_data gcc_sm7250_driver_data = {")
    gcc = gcc.replace("\t.use_rpm = true,\n", "")
    gcc = gcc.replace("\t.driver_data = &gcc_sm7250_driver_data,\n", "")
    assert ".use_rpm" not in gcc and "driver_data" not in gcc
    old_probe = ("static int gcc_sm7250_probe(struct platform_device *pdev)\n"
                 "{\n\treturn qcom_cc_probe(pdev, &gcc_sm7250_desc);\n}\n")
    new_probe = """static int gcc_sm7250_probe(struct platform_device *pdev)
{
\tstruct regmap *regmap;
\tint i;

\tregmap = qcom_cc_map(pdev, &gcc_sm7250_desc);
\tif (IS_ERR(regmap))
\t\treturn PTR_ERR(regmap);

\t/*
\t * 5.10 has no qcom_cc_driver_data plumbing: replicate the SM7250
\t * downstream critical CBCR votes and the MISC register setup here.
\t */
\tfor (i = 0; i < ARRAY_SIZE(gcc_sm7250_critical_cbcrs); i++)
\t\tregmap_update_bits(regmap, gcc_sm7250_critical_cbcrs[i],
\t\t\t\t   BIT(0), BIT(0));

\tgcc_sm7250_clk_regs_configure(&pdev->dev, regmap);

\treturn qcom_cc_really_probe(pdev, &gcc_sm7250_desc, regmap);
}
"""
    assert old_probe in gcc
    gcc = gcc.replace(old_probe, new_probe)
    open(os.path.join(root, "drivers/clk/qcom/gcc-sm7250.c"), "w", encoding="utf-8").write(gcc)

    edit(root, "drivers/clk/qcom/Kconfig", "config SM_GPUCC_8150\n",
         """config SM_GCC_7250
\ttristate "SM7250 Global Clock Controller"
\tselect QCOM_GDSC
\thelp
\t  Support for the global clock controller on SM7250 devices.

config SM_GPUCC_7250
\ttristate "SM7250 Graphics Clock Controller"
\tselect SM_GCC_7250
\tselect QCOM_GDSC
\thelp
\t  Support for the graphics clock controller on SM7250 devices.

config SM_GPUCC_8150
""")
    edit(root, "drivers/clk/qcom/Makefile",
         "obj-$(CONFIG_SM_GCC_8250) += gcc-sm8250.o\n",
         "obj-$(CONFIG_SM_GCC_8250) += gcc-sm8250.o\n"
         "obj-$(CONFIG_SM_GCC_7250) += gcc-sm7250.o\n"
         "obj-$(CONFIG_SM_GPUCC_7250) += gpucc-sm7250.o\n")

    # -------------------------------------------- pinctrl-sm7250 (7.3 -> 5.10)
    pin = fetch("drivers/pinctrl/qcom/pinctrl-sm7250.c")
    pat = re.compile(r"\.grp = PINCTRL_PINGROUP\(([^,]+),\s*\\\n\s*"
                     r"([A-Za-z0-9_#]+),\s*\\\n\s*ARRAY_SIZE\(([^)]+)\)\),")
    pin, n = pat.subn(lambda m: ".name = %s, \\\n\t\t.pins = %s, \\\n\t\t.npins = ARRAY_SIZE(%s),"
                      % (m.group(1), m.group(2), m.group(3)), pin)
    assert n == 3, n
    old_fn = "static const struct pinfunction sm7250_functions[] = {"
    assert old_fn in pin
    pin = pin.replace(old_fn, """#ifndef MSM_PIN_FUNCTION
#define MSM_PIN_FUNCTION(fname) { #fname, fname##_groups, ARRAY_SIZE(fname##_groups) }
#endif

static const struct msm_function sm7250_functions[] = {""")
    open(os.path.join(root, "drivers/pinctrl/qcom/pinctrl-sm7250.c"), "w", encoding="utf-8").write(pin)

    p = os.path.join(root, "drivers/pinctrl/qcom/Kconfig")
    s = open(p).read()
    if "PINCTRL_SM7250" not in s:
        idx = s.rfind("\nendif")
        s = s[:idx] + """

config PINCTRL_SM7250
\ttristate "Qualcomm Technologies Inc SM7250 pin controller driver"
\tdepends on GPIOLIB && OF
\tselect PINCTRL_MSM
\thelp
\t  This is the pinctrl, pinmux, pinconf and gpiolib driver for the
\t  Qualcomm Technologies Inc TLMM block found on the Qualcomm
\t  Technologies Inc SM7250 platform.
""" + s[idx:]
        open(p, "w").write(s)
    edit(root, "drivers/pinctrl/qcom/Makefile",
         "obj-$(CONFIG_PINCTRL_SM8250) += pinctrl-sm8250.o\n",
         "obj-$(CONFIG_PINCTRL_SM8250) += pinctrl-sm8250.o\n"
         "obj-$(CONFIG_PINCTRL_SM7250) += pinctrl-sm7250.o\n")

    edit(root, "drivers/pinctrl/qcom/pinctrl-msm.h",
         "\tbool wakeirq_dual_edge_errata;\n\tunsigned int gpio_func;\n};\n",
         """\tbool wakeirq_dual_edge_errata;
\tunsigned int gpio_func;
\t/* Optional: override default valid_mask init (some SoC have dead GPIO slots) */
\tint (*init_valid_mask)(struct gpio_chip *gc,
\t\t\t       unsigned long *valid_mask,
\t\t\t       unsigned int ngpios);
\t/* If true: gpiochip has no get_direction; skip per-pin ctl reads at registration */
\tbool no_get_direction;
};
""")
    edit(root, "drivers/pinctrl/qcom/pinctrl-msm.c",
         "static int msm_gpio_irq_set_type(struct irq_data *d, unsigned int type)\n{",
         """static void msm_gpio_irq_soc_init_valid_mask(struct gpio_chip *gc,
\t\t\t\t\t    unsigned long *valid_mask,
\t\t\t\t\t    unsigned int ngpios)
{
\tstruct msm_pinctrl *pctrl = gpiochip_get_data(gc);

\tpctrl->soc->init_valid_mask(gc, valid_mask, ngpios);
\tmsm_gpio_irq_init_valid_mask(gc, valid_mask, ngpios);
}

static int msm_gpio_irq_set_type(struct irq_data *d, unsigned int type)
{""")
    edit(root, "drivers/pinctrl/qcom/pinctrl-msm.c",
         "\tif (msm_gpio_needs_valid_mask(pctrl))\n\t\tchip->init_valid_mask = msm_gpio_init_valid_mask;\n",
         """\tif (pctrl->soc->init_valid_mask)
\t\tchip->init_valid_mask = pctrl->soc->init_valid_mask;
\telse if (msm_gpio_needs_valid_mask(pctrl))
\t\tchip->init_valid_mask = msm_gpio_init_valid_mask;
\tif (pctrl->soc->no_get_direction)
\t\tchip->get_direction = NULL;
""")
    edit(root, "drivers/pinctrl/qcom/pinctrl-msm.c",
         "\tgirq->parents[0] = pctrl->irq;\n\tgirq->init_valid_mask = msm_gpio_irq_init_valid_mask;\n",
         """\tgirq->parents[0] = pctrl->irq;
\tgirq->init_valid_mask = pctrl->soc->init_valid_mask ?
\t\tmsm_gpio_irq_soc_init_valid_mask : msm_gpio_irq_init_valid_mask;
""")

    # -------------------------------------------------------- QMP header macros
    edit(root, "drivers/phy/qualcomm/phy-qcom-qmp.h",
         "#define QPHY_V4_PCS_UFS_RX_MIN_HIBERN8_TIME\t\t\t0x150\n",
         "#define QPHY_V4_PCS_UFS_RX_MIN_HIBERN8_TIME\t\t\t0x150\n"
         "#define QPHY_V4_PCS_UFS_RX_SIGDET_CTRL1\t\t\t\t0x154\n")
    p = os.path.join(root, "drivers/phy/qualcomm/phy-qcom-qmp.h")
    lines = open(p).read().split("\n")
    if not any(l.startswith("#define QSERDES_V4_TX_LANE_MODE_3") for l in lines):
        for i, l in enumerate(lines):
            if l.startswith("#define QSERDES_V4_TX_LANE_MODE_1"):
                lines.insert(i + 1, "#define QSERDES_V4_TX_LANE_MODE_3\t\t\t\t0x8c")
                break
        open(p, "w").write("\n".join(lines))

    # -------------------------------------------------------------- QMP driver
    block = open(os.path.join(FILES, "qmp_sm7250_block.c"), encoding="utf-8").read()
    p = os.path.join(root, "drivers/phy/qualcomm/phy-qcom-qmp.c")
    s = open(p).read()
    if "sm7250_ufsphy_cfg" not in s:
        anchor = "static const struct qmp_phy_cfg sm8150_ufsphy_cfg = {"
        assert anchor in s
        s = s.replace(anchor, block + anchor, 1)
        old = ('\t\t.compatible = "qcom,sm8250-qmp-ufs-phy",\n'
               '\t\t.data = &sm8150_ufsphy_cfg,')
        assert old in s
        s = s.replace(old, old + '\n\t}, {\n'
                      '\t\t.compatible = "qcom,sm7250-qmp-ufs-phy",\n'
                      '\t\t.data = &sm7250_ufsphy_cfg,', 1)
        open(p, "w").write(s)

    # --------------------------------------------------------- RPMh clock/PDC
    p = os.path.join(root, "include/dt-bindings/clock/qcom,rpmh.h")
    s = open(p).read()
    if "RPMH_QLINK_CLK" not in s:
        old = "#define RPMH_LN_BB_CLK1_A\t\t\t14\n"
        assert old in s
        s = s.replace(old, old + """#define RPMH_CE_CLK\t\t\t\t15
#define RPMH_QPIC_CLK\t\t\t\t16
#define RPMH_DIV_CLK1\t\t\t\t17
#define RPMH_DIV_CLK1_A\t\t\t\t18
#define RPMH_RF_CLK4\t\t\t\t19
#define RPMH_RF_CLK4_A\t\t\t\t20
#define RPMH_RF_CLK5\t\t\t\t21
#define RPMH_RF_CLK5_A\t\t\t\t22
#define RPMH_PKA_CLK\t\t\t\t23
#define RPMH_HWKM_CLK\t\t\t\t24
#define RPMH_QLINK_CLK\t\t\t\t25
#define RPMH_QLINK_CLK_A\t\t\t26
#define RPMH_LN_BB_CLK4\t\t\t\t27
#define RPMH_LN_BB_CLK4_A\t\t\t28
""", 1)
        open(p, "w").write(s)

    edit(root, "drivers/clk/qcom/clk-rpmh.c",
         'DEFINE_CLK_RPMH_BCM(sdm845, ipa, "IP0");\n',
         '''DEFINE_CLK_RPMH_BCM(sdm845, ipa, "IP0");

/* SM7250 (lito) RPMh clocks */
DEFINE_CLK_RPMH_ARC(sm7250, bi_tcxo, bi_tcxo_ao, "xo.lvl", 0x3, 2);
DEFINE_CLK_RPMH_VRM(sm7250, ln_bb_clk2, ln_bb_clk2_ao, "lnbclka2", 2);
DEFINE_CLK_RPMH_VRM(sm7250, ln_bb_clk3, ln_bb_clk3_ao, "lnbclka3", 2);
DEFINE_CLK_RPMH_VRM(sm7250, rf_clk1, rf_clk1_ao, "rfclkd1", 1);
DEFINE_CLK_RPMH_VRM(sm7250, rf_clk2, rf_clk2_ao, "rfclkd2", 1);
DEFINE_CLK_RPMH_VRM(sm7250, rf_clk3, rf_clk3_ao, "rfclkd3", 1);
DEFINE_CLK_RPMH_VRM(sm7250, rf_clk4, rf_clk4_ao, "rfclkd4", 1);
DEFINE_CLK_RPMH_BCM(sm7250, ipa, "IP0");
DEFINE_CLK_RPMH_ARC(sm7250, qlink, qlink_ao, "qphy.lvl", 0x1, 4);
''')
    edit(root, "drivers/clk/qcom/clk-rpmh.c",
         "static struct clk_hw *sm8150_rpmh_clocks[] = {",
         """static struct clk_hw *sm7250_rpmh_clocks[] = {
\t[RPMH_CXO_CLK]\t\t= &sm7250_bi_tcxo.hw,
\t[RPMH_CXO_CLK_A]\t= &sm7250_bi_tcxo_ao.hw,
\t[RPMH_LN_BB_CLK2]\t= &sm7250_ln_bb_clk2.hw,
\t[RPMH_LN_BB_CLK2_A]\t= &sm7250_ln_bb_clk2_ao.hw,
\t[RPMH_LN_BB_CLK3]\t= &sm7250_ln_bb_clk3.hw,
\t[RPMH_LN_BB_CLK3_A]\t= &sm7250_ln_bb_clk3_ao.hw,
\t[RPMH_RF_CLK1]\t\t= &sm7250_rf_clk1.hw,
\t[RPMH_RF_CLK1_A]\t= &sm7250_rf_clk1_ao.hw,
\t[RPMH_RF_CLK2]\t\t= &sm7250_rf_clk2.hw,
\t[RPMH_RF_CLK2_A]\t= &sm7250_rf_clk2_ao.hw,
\t[RPMH_RF_CLK3]\t\t= &sm7250_rf_clk3.hw,
\t[RPMH_RF_CLK3_A]\t= &sm7250_rf_clk3_ao.hw,
\t[RPMH_RF_CLK4]\t\t= &sm7250_rf_clk4.hw,
\t[RPMH_RF_CLK4_A]\t= &sm7250_rf_clk4_ao.hw,
\t[RPMH_IPA_CLK]\t\t= &sm7250_ipa.hw,
\t[RPMH_QLINK_CLK]\t= &sm7250_qlink.hw,
\t[RPMH_QLINK_CLK_A]\t= &sm7250_qlink_ao.hw,
};

static const struct clk_rpmh_desc clk_rpmh_sm7250 = {
\t.clks = sm7250_rpmh_clocks,
\t.num_clks = ARRAY_SIZE(sm7250_rpmh_clocks),
};

static struct clk_hw *sm8150_rpmh_clocks[] = {""")
    p = os.path.join(root, "drivers/clk/qcom/clk-rpmh.c")
    s = open(p).read()
    if 'compatible = "qcom,sm7250-rpmh-clk"' not in s:
        m = re.search(r'(\{ \.compatible = "qcom,sm8250-rpmh-clk", \.data = &clk_rpmh_sm8250 ?\},\n)', s)
        assert m
        s = s.replace(m.group(1), m.group(1) +
                      '\t{ .compatible = "qcom,sm7250-rpmh-clk", .data = &clk_rpmh_sm7250 },\n', 1)
        open(p, "w").write(s)

    p = os.path.join(root, "include/dt-bindings/power/qcom-rpmpd.h")
    s = open(p).read()
    if "SM7250_CX" not in s:
        old = "#define SDM845_MSS\t8\n"
        assert old in s
        s = s.replace(old, old + """#define SDM845_MSS_AO\t9

#define SM7250_CX\t0
#define SM7250_CX_AO\t1
#define SM7250_EBI\t2
#define SM7250_GFX\t3
#define SM7250_LCX\t4
#define SM7250_LMX\t5
#define SM7250_MSS\t6
#define SM7250_MX\t7
#define SM7250_MX_AO\t8
""", 1)
        open(p, "w").write(s)

    edit(root, "drivers/soc/qcom/rpmhpd.c", "/* SC7180 RPMH powerdomains */",
         """/* SM7250 (lito) RPMH powerdomains */
static struct rpmhpd *sm7250_rpmhpds[] = {
\t[SM7250_CX] = &sdm845_cx,
\t[SM7250_CX_AO] = &sdm845_cx_ao,
\t[SM7250_EBI] = &sdm845_ebi,
\t[SM7250_GFX] = &sdm845_gfx,
\t[SM7250_LCX] = &sdm845_lcx,
\t[SM7250_LMX] = &sdm845_lmx,
\t[SM7250_MSS] = &sdm845_mss,
\t[SM7250_MX] = &sdm845_mx,
\t[SM7250_MX_AO] = &sdm845_mx_ao,
};

static const struct rpmhpd_desc sm7250_desc = {
\t.rpmhpds = sm7250_rpmhpds,
\t.num_pds = ARRAY_SIZE(sm7250_rpmhpds),
};

/* SC7180 RPMH powerdomains */""")
    edit(root, "drivers/soc/qcom/rpmhpd.c",
         '\t{ .compatible = "qcom,sm8250-rpmhpd", .data = &sm8250_desc },\n',
         '\t{ .compatible = "qcom,sm8250-rpmhpd", .data = &sm8250_desc },\n'
         '\t{ .compatible = "qcom,sm7250-rpmhpd", .data = &sm7250_desc },\n')

    # ---------------------------------------------------------- UFS host driver
    p = os.path.join(root, "drivers/scsi/ufs/ufs-qcom.h")
    s = open(p).read()
    old = "\tstruct gpio_desc *device_reset;\n"
    if "dev_reset_pctrl" not in s:
        assert old in s
        s = s.replace(old, """\tstruct gpio_desc *device_reset;
\tstruct pinctrl *dev_reset_pctrl;
\tstruct pinctrl_state *dev_reset_assert;
\tstruct pinctrl_state *dev_reset_deassert;
\t/* SM7250 (lito) requires a slightly more conservative bring-up sequence */
\tbool defer_device_reset;
\tbool force_32bit_dma;
\tbool disable_clk_gating;
\tbool link_started;
""", 1)
        open(p, "w").write(s)

    edit(root, "drivers/scsi/ufs/ufs-qcom.c",
         "#include <linux/reset-controller.h>\n",
         "#include <linux/pinctrl/consumer.h>\n#include <linux/reset-controller.h>\n")
    edit(root, "drivers/scsi/ufs/ufs-qcom.c",
         """static void ufs_qcom_device_reset_ctrl(struct ufs_hba *hba, bool asserted)
{
\tstruct ufs_qcom_host *host = ufshcd_get_variant(hba);

\t/* reset gpio is optional */
\tif (!host->device_reset)
\t\treturn;

\tgpiod_set_value_cansleep(host->device_reset, asserted);
}""",
         """static void ufs_qcom_device_reset_ctrl(struct ufs_hba *hba, bool asserted)
{
\tstruct ufs_qcom_host *host = ufshcd_get_variant(hba);

\t/*
\t * A device reset pulse before the first link startup breaks link
\t * training on SM7250 (lito).
\t */
\tif (host->defer_device_reset && !host->link_started)
\t\treturn;

\tif (host->device_reset) {
\t\tgpiod_set_value_cansleep(host->device_reset, asserted);
\t\treturn;
\t}

\t/* Fall back to the dev-reset-assert/deassert pinctrl states */
\tif (host->dev_reset_pctrl && host->dev_reset_assert)
\t\tpinctrl_select_state(host->dev_reset_pctrl,
\t\t\tasserted ? host->dev_reset_assert : host->dev_reset_deassert);
}""")
    edit(root, "drivers/scsi/ufs/ufs-qcom.c",
         "\tcase POST_CHANGE:\n\t\tufs_qcom_link_startup_post_change(hba);\n\t\tbreak;",
         "\tcase POST_CHANGE:\n\t\thost->link_started = true;\n\t\tufs_qcom_link_startup_post_change(hba);\n\t\tbreak;")
    edit(root, "drivers/scsi/ufs/ufs-qcom.c",
         "\t/* reset gpio is optional */\n\tif (!host->device_reset)\n\t\treturn -EOPNOTSUPP;",
         "\t/* reset gpio / pinctrl reset line is optional */\n\tif (!host->device_reset && !host->dev_reset_assert)\n\t\treturn -EOPNOTSUPP;")
    edit(root, "drivers/scsi/ufs/ufs-qcom.c",
         "\thba->caps |= UFSHCD_CAP_CLK_GATING | UFSHCD_CAP_HIBERN8_WITH_CLK_GATING;\n\thba->caps |= UFSHCD_CAP_CLK_SCALING;",
         "\tif (!host->disable_clk_gating)\n\t\thba->caps |= UFSHCD_CAP_CLK_GATING | UFSHCD_CAP_HIBERN8_WITH_CLK_GATING;\n\thba->caps |= UFSHCD_CAP_CLK_SCALING;")
    edit(root, "drivers/scsi/ufs/ufs-qcom.c",
         """static int ufs_qcom_apply_dev_quirks(struct ufs_hba *hba)
{
\tint err = 0;

\tif (hba->dev_quirks & UFS_DEVICE_QUIRK_HOST_PA_SAVECONFIGTIME)
\t\terr = ufs_qcom_quirk_host_pa_saveconfigtime(hba);
""",
         """static int ufs_qcom_apply_dev_quirks(struct ufs_hba *hba)
{
\tstruct ufs_qcom_host *host = ufshcd_get_variant(hba);
\tint err = 0;

\tif (hba->dev_quirks & UFS_DEVICE_QUIRK_HOST_PA_SAVECONFIGTIME ||
\t    host->force_32bit_dma)
\t\terr = ufs_qcom_quirk_host_pa_saveconfigtime(hba);
""")
    edit(root, "drivers/scsi/ufs/ufs-qcom.c",
         "\thost->hba = hba;\n\tufshcd_set_variant(hba, host);\n",
         """\thost->hba = hba;
\tufshcd_set_variant(hba, host);

\tif (of_device_is_compatible(dev->of_node, "qcom,sm7250-ufshc")) {
\t\thost->defer_device_reset = true;
\t\thost->force_32bit_dma = true;
\t\thost->disable_clk_gating = true;
\t}
""")
    edit(root, "drivers/scsi/ufs/ufs-qcom.c",
         """\thost->device_reset = devm_gpiod_get_optional(dev, "reset",
\t\t\t\t\t\t     GPIOD_OUT_HIGH);
\tif (IS_ERR(host->device_reset)) {
\t\terr = PTR_ERR(host->device_reset);
\t\tif (err != -EPROBE_DEFER)
\t\t\tdev_err(dev, "failed to acquire reset gpio: %d\\n", err);
\t\tgoto out_variant_clear;
\t}
""",
         """\thost->device_reset = devm_gpiod_get_optional(dev, "reset",
\t\t\t\t\t\t     GPIOD_OUT_HIGH);
\tif (IS_ERR(host->device_reset)) {
\t\terr = PTR_ERR(host->device_reset);
\t\tif (err != -EPROBE_DEFER)
\t\t\tdev_err(dev, "failed to acquire reset gpio: %d\\n", err);
\t\tgoto out_variant_clear;
\t}

\thost->dev_reset_pctrl = devm_pinctrl_get(dev);
\tif (!IS_ERR(host->dev_reset_pctrl)) {
\t\thost->dev_reset_assert = pinctrl_lookup_state(host->dev_reset_pctrl,
\t\t\t\t\t\t\t      "dev-reset-assert");
\t\thost->dev_reset_deassert = pinctrl_lookup_state(host->dev_reset_pctrl,
\t\t\t\t\t\t\t\t"dev-reset-deassert");
\t\tif (IS_ERR(host->dev_reset_assert) ||
\t\t    IS_ERR(host->dev_reset_deassert)) {
\t\t\thost->dev_reset_assert = NULL;
\t\t\thost->dev_reset_deassert = NULL;
\t\t}
\t} else {
\t\thost->dev_reset_pctrl = NULL;
\t}
""")
    edit(root, "drivers/scsi/ufs/ufs-qcom.c",
         '\t{ .compatible = "qcom,ufshc"},',
         '\t{ .compatible = "qcom,ufshc"},\n\t{ .compatible = "qcom,sm7250-ufshc"},')
    edit(root, "drivers/scsi/ufs/ufshcd.c",
         "static int ufshcd_set_dma_mask(struct ufs_hba *hba)\n{\n\tif (hba->capabilities & MASK_64_ADDRESSING_SUPPORT) {",
         """static int ufshcd_set_dma_mask(struct ufs_hba *hba)
{
\t/*
\t * SM7250 (lito) UFS controller: no IOMMU and 32-bit DMA only, force a
\t * 32-bit mask even if MASK_64_ADDRESSING_SUPPORT is advertised.
\t */
\tif ((hba->capabilities & MASK_64_ADDRESSING_SUPPORT) &&
\t    !of_device_is_compatible(hba->dev->of_node, "qcom,sm7250-ufshc")) {""")

    # ------------------------------------------------------ Adreno 620 (compile level)
    edit(root, "drivers/gpu/drm/msm/adreno/adreno_device.c",
         """\t}, {
\t\t.rev = ADRENO_REV(6, 5, 0, ANY_ID),
\t\t.revn = 650,
\t\t.name = "A650",""",
         """\t}, {
\t\t/* SM7250 (lito) Adreno 620: treated as A650 family in 5.10 */
\t\t.rev = ADRENO_REV(6, 2, 0, ANY_ID),
\t\t.revn = 650,
\t\t.name = "A620",
\t\t.fw = {
\t\t\t[ADRENO_FW_SQE] = "a650_sqe.fw",
\t\t\t[ADRENO_FW_GMU] = "a650_gmu.bin",
\t\t},
\t\t.gmem = SZ_512K,
\t\t.inactive_period = DRM_MSM_INACTIVE_PERIOD,
\t\t.init = a6xx_gpu_init,
\t\t.zapfw = "a620_zap.mdt",
\t\t.hwcg = a650_hwcg,
\t}, {
\t\t.rev = ADRENO_REV(6, 5, 0, ANY_ID),
\t\t.revn = 650,
\t\t.name = "A650",""")


    # -------------------------------------------------- A620 GPU bring-up (r126)
    edit(root, "drivers/gpu/drm/msm/adreno/adreno_gpu.h",
         """static inline int adreno_is_a650(struct adreno_gpu *gpu)
{
       return gpu->revn == 650;
}""",
         """static inline int adreno_is_a650(struct adreno_gpu *gpu)
{
       return gpu->revn == 650;
}

static inline int adreno_is_a620(struct adreno_gpu *gpu)
{
       return gpu->revn == 650 && gpu->rev.core == 6 &&
              gpu->rev.major == 2 && gpu->rev.minor == 0;
}""")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx.xml.h",
         "#define REG_A6XX_RBBM_INT_0_STATUS\t\t\t\t0x00000201\n",
         "#define REG_A6XX_RBBM_GBIF_HALT\t\t\t\t\t0x00000016\n\n"
         "#define REG_A6XX_RBBM_INT_0_STATUS\t\t\t\t0x00000201\n")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gmu.xml.h",
         "#define REG_A6XX_GPU_GMU_AO_GMU_CGC_MODE_CNTL\t\t\t0x00009309\n",
         "#define REG_A6XX_GPU_GMU_AO_GMU_CGC_MODE_CNTL\t\t\t0x00009309\n"
         "#define REG_A6XX_GMU_CX_GMU_WFI_CONFIG\t\t\t\t0x00005002\n")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """#include <linux/devfreq.h>

#define GPU_PAS_ID 13
""",
         """#include <linux/devfreq.h>
#include <linux/moduleparam.h>

#define GPU_PAS_ID 13

static int k7gpu_ops;
module_param(k7gpu_ops, int, 0644);
MODULE_PARM_DESC(k7gpu_ops, "K7 GPU r126 optional ops bitmask (0=r116 path)");
""")

    # a6xx_set_hwcg(): A620 GMU AO clock gating + WFI config (bit1)
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\tif (!adreno_gpu->info->hwcg)
\t\treturn;

\tif (adreno_is_a630(adreno_gpu))""",
         """\tif (!adreno_gpu->info->hwcg)
\t\treturn;

\tif ((k7gpu_ops & 2) && adreno_is_a620(adreno_gpu)) {
\t\tdev_err(&gpu->pdev->dev, "K7GPU: CGC+WFI writes\\n");
\t\tgmu_write(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_MODE_CNTL,
\t\t\t  state ? 0x00020202 : 0);
\t\tgmu_write(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_DELAY_CNTL,
\t\t\t  state ? 0x00010111 : 0);
\t\tgmu_write(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_HYST_CNTL,
\t\t\t  state ? 0x00005555 : 0);
\t\tgmu_write(gmu, REG_A6XX_GMU_CX_GMU_WFI_CONFIG,
\t\t\t  state ? 0x00000002 : 0);
\t}

\tif (adreno_is_a630(adreno_gpu))""")

    # a6xx_hw_init(): markers + optional GBIF clear (bit0); OOB call unchanged
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\t/* Make sure the GMU keeps the GPU on while we set it up */
\ta6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);

\tgpu_write(gpu, REG_A6XX_RBBM_SECVID_TSB_CNTL, 0);""",
         """\tdev_err(&gpu->pdev->dev, "K7GPU: r126 hw_init ops=%d\\n", k7gpu_ops);

\tif ((k7gpu_ops & 16) && adreno_is_a620(adreno_gpu)) {
\t\tadreno_gpu->base.hw_apriv = false;
\t\tdev_err(&gpu->pdev->dev, "K7GPU: force hw_apriv=0\\n");
\t}

\t/* Make sure the GMU keeps the GPU on while we set it up */
\ta6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);

\tif ((k7gpu_ops & 1) && a6xx_has_gbif(adreno_gpu)) {
\t\tdev_err(&gpu->pdev->dev, "K7GPU: GBIF halt clear writes\\n");
\t\tgpu_write(gpu, REG_A6XX_GBIF_HALT, 0);
\t\tgpu_write(gpu, REG_A6XX_RBBM_GBIF_HALT, 0);
\t}

\tgpu_write(gpu, REG_A6XX_RBBM_SECVID_TSB_CNTL, 0);""")

    # A620 PC_DBG_ECO_CNTL: prim_fifo 0x10000 | disable_tseskip bit9 (bit2)
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\t/* Setting the primFifo thresholds default values */
\tif (adreno_is_a650(adreno_gpu))
\t\tgpu_write(gpu, REG_A6XX_PC_DBG_ECO_CNTL, 0x00300000);
\telse if (adreno_is_a640(adreno_gpu))""",
         """\t/* Setting the primFifo thresholds default values */
\tif ((k7gpu_ops & 4) && adreno_is_a620(adreno_gpu)) {
\t\tdev_err(&gpu->pdev->dev, "K7GPU: PC_DBG_ECO_CNTL A620=0x10200\\n");
\t\tgpu_write(gpu, REG_A6XX_PC_DBG_ECO_CNTL, 0x00010200);
\t} else if (adreno_is_a650(adreno_gpu))
\t\tgpu_write(gpu, REG_A6XX_PC_DBG_ECO_CNTL, 0x00300000);
\telse if (adreno_is_a640(adreno_gpu))""")

    # a6xx_cp_init(): timeout dump helper call
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\ta6xx_flush(gpu, ring);
\treturn a6xx_idle(gpu, ring) ? 0 : -EINVAL;
}""",
         """\ta6xx_flush(gpu, ring);
\tif (a6xx_idle(gpu, ring))
\t\treturn 0;

\tk7_cp_fail_dump(gpu, ring);
\treturn -EINVAL;
}""")

    # a6xx_gmu.c: A620 PDC VRM rail TCS1/TCS3 4th command (vendor-only A620 fix)
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gmu.c",
         """\tvoid __iomem *seqptr = a6xx_gmu_get_mmio(pdev, "gmu_pdc_seq");
\tuint32_t pdc_address_offset;
""",
         """\tvoid __iomem *seqptr = a6xx_gmu_get_mmio(pdev, "gmu_pdc_seq");
\tuint32_t pdc_address_offset;
\tu32 vrm_resource_addr = cmd_db_read_addr("vrm.soc");
""")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gmu.c",
         """\t/* Setup RSC PDC handshake for sleep and wakeup */
\tgmu_write_rscc(gmu, REG_A6XX_RSCC_PDC_SLAVE_ID_DRV0, 1);""",
         """\tdev_err(gmu->dev, "K7GPU: pdc vrm=%x xo=%x a620=%d\\n",
\t\tvrm_resource_addr, pdc_address_offset, adreno_is_a620(adreno_gpu));

\t/* Setup RSC PDC handshake for sleep and wakeup */
\tgmu_write_rscc(gmu, REG_A6XX_RSCC_PDC_SLAVE_ID_DRV0, 1);""")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gmu.c",
         """\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD0_MSGID + 8, 0x10108);
\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD0_ADDR + 8, pdc_address_offset);
\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD0_DATA + 8, 0x0);
""",
         """\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD0_MSGID + 8, 0x10108);
\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD0_ADDR + 8, pdc_address_offset);
\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD0_DATA + 8, 0x0);

\tif (vrm_resource_addr && adreno_is_a620(adreno_gpu)) {
\t\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD0_MSGID + 12, 0x10108);
\t\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD0_ADDR + 12, vrm_resource_addr + 0x4);
\t\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD0_DATA + 12, 0x0);
\t}
""")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gmu.c",
         """\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD0_MSGID + 8, 0x10108);
\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD0_ADDR + 8, pdc_address_offset);
\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD0_DATA + 8, 0x3);
""",
         """\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD0_MSGID + 8, 0x10108);
\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD0_ADDR + 8, pdc_address_offset);
\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD0_DATA + 8, 0x3);

\tif (vrm_resource_addr && adreno_is_a620(adreno_gpu)) {
\t\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD0_MSGID + 12, 0x10108);
\t\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD0_ADDR + 12, vrm_resource_addr + 0x4);
\t\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD0_DATA + 12, 0x1);
\t}
""")

    # r126: add fields, vendor protect/pwrup helpers, selective hooks
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.h",
         """\tstruct drm_gem_object *shadow_bo;
\tuint64_t shadow_iova;
\tuint32_t *shadow;

\tbool has_whereami;
};""",
         """\tstruct drm_gem_object *shadow_bo;
\tuint64_t shadow_iova;
\tuint32_t *shadow;

\tbool has_whereami;

\t/* K7 r126: A620 CP_INIT pwrup register list */
\tstruct drm_gem_object *pwrup_bo;
\tuint64_t pwrup_iova;
\tu32 *pwrup;
};""")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """static int a6xx_cp_init(struct msm_gpu *gpu)
{
\tstruct msm_ringbuffer *ring = gpu->rb[0];
""",
         """/* K7 r126: A620 vendor-equivalent CP protection + pwrup register list */
#define K7_CP_PROTECT(n) (0x00000850 + (n))

static u32 k7_a620_prot_val(u32 start, u32 end, u32 noaccess)
{
\treturn (start & 0x3ffff) | (((end - start) & 0x1fff) << 18) |
\t\t((noaccess & 1) << 31);
}

static void k7_a620_cp_protect(struct msm_gpu *gpu)
{
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_CNTL, 0x0000000b);
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(0), k7_a620_prot_val(0x00000, 0x004ff, 0));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(1), k7_a620_prot_val(0x00501, 0x00506, 0));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(2), k7_a620_prot_val(0x0050b, 0x007ff, 0));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(3), k7_a620_prot_val(0x0050e, 0x0050e, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(4), k7_a620_prot_val(0x00510, 0x00510, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(5), k7_a620_prot_val(0x00534, 0x00534, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(6), k7_a620_prot_val(0x00800, 0x00882, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(7), k7_a620_prot_val(0x008a0, 0x008a8, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(8), k7_a620_prot_val(0x008ab, 0x008cf, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(9), k7_a620_prot_val(0x008d0, 0x0098c, 0));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(10), k7_a620_prot_val(0x00900, 0x0094d, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(11), k7_a620_prot_val(0x0098d, 0x00bff, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(12), k7_a620_prot_val(0x00e00, 0x00e01, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(13), k7_a620_prot_val(0x00e03, 0x00e0f, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(14), k7_a620_prot_val(0x03c00, 0x03cc3, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(15), k7_a620_prot_val(0x03cc4, 0x05cc3, 0));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(16), k7_a620_prot_val(0x08630, 0x087ff, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(17), k7_a620_prot_val(0x08e00, 0x08e00, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(18), k7_a620_prot_val(0x08e08, 0x08e08, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(19), k7_a620_prot_val(0x08e50, 0x08e6f, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(20), k7_a620_prot_val(0x08e80, 0x090ff, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(21), k7_a620_prot_val(0x09624, 0x097ff, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(22), k7_a620_prot_val(0x09e60, 0x09e71, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(23), k7_a620_prot_val(0x09e78, 0x09fff, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(24), k7_a620_prot_val(0x0a630, 0x0a7ff, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(25), k7_a620_prot_val(0x0ae02, 0x0ae02, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(26), k7_a620_prot_val(0x0ae50, 0x0b17f, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(27), k7_a620_prot_val(0x0b604, 0x0b604, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(28), k7_a620_prot_val(0x0b608, 0x0b60f, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(29), k7_a620_prot_val(0x0be02, 0x0be03, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(30), k7_a620_prot_val(0x0be20, 0x0d5ff, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(31), k7_a620_prot_val(0x0f000, 0x0fbff, 1));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(32), k7_a620_prot_val(0x0fc00, 0x11bff, 0));
\tgpu_write(gpu, REG_A6XX_CP_PROTECT_REG(47), k7_a620_prot_val(0x11c00, 0x11c00, 1));
}

static const u32 k7_pwrup_ifpc[] = {
\tREG_A6XX_CP_CHICKEN_DBG, REG_A6XX_CP_DBG_ECO_CNTL, REG_A6XX_CP_PROTECT_CNTL, K7_CP_PROTECT(0),
\tK7_CP_PROTECT(1), K7_CP_PROTECT(2), K7_CP_PROTECT(3), K7_CP_PROTECT(4),
\tK7_CP_PROTECT(5), K7_CP_PROTECT(6), K7_CP_PROTECT(7), K7_CP_PROTECT(8),
\tK7_CP_PROTECT(9), K7_CP_PROTECT(10), K7_CP_PROTECT(11), K7_CP_PROTECT(12),
\tK7_CP_PROTECT(13), K7_CP_PROTECT(14), K7_CP_PROTECT(15), K7_CP_PROTECT(16),
\tK7_CP_PROTECT(17), K7_CP_PROTECT(18), K7_CP_PROTECT(19), K7_CP_PROTECT(20),
\tK7_CP_PROTECT(21), K7_CP_PROTECT(22), K7_CP_PROTECT(23), K7_CP_PROTECT(24),
\tK7_CP_PROTECT(25), K7_CP_PROTECT(26), K7_CP_PROTECT(27), K7_CP_PROTECT(28),
\tK7_CP_PROTECT(29), K7_CP_PROTECT(30), K7_CP_PROTECT(31), REG_A6XX_CP_AHB_CNTL,
};

static const u32 k7_pwrup_main[] = {
\tREG_A6XX_VSC_ADDR_MODE_CNTL, REG_A6XX_GRAS_ADDR_MODE_CNTL, REG_A6XX_RB_ADDR_MODE_CNTL, REG_A6XX_PC_ADDR_MODE_CNTL,
\tREG_A6XX_HLSQ_ADDR_MODE_CNTL, REG_A6XX_VFD_ADDR_MODE_CNTL, REG_A6XX_VPC_ADDR_MODE_CNTL, REG_A6XX_UCHE_ADDR_MODE_CNTL,
\tREG_A6XX_SP_ADDR_MODE_CNTL, REG_A6XX_TPL1_ADDR_MODE_CNTL, REG_A6XX_UCHE_WRITE_RANGE_MAX_LO, REG_A6XX_UCHE_WRITE_RANGE_MAX_HI,
\tREG_A6XX_UCHE_TRAP_BASE_LO, REG_A6XX_UCHE_TRAP_BASE_HI, REG_A6XX_UCHE_WRITE_THRU_BASE_LO, REG_A6XX_UCHE_WRITE_THRU_BASE_HI,
\tREG_A6XX_UCHE_GMEM_RANGE_MIN_LO, REG_A6XX_UCHE_GMEM_RANGE_MIN_HI, REG_A6XX_UCHE_GMEM_RANGE_MAX_LO, REG_A6XX_UCHE_GMEM_RANGE_MAX_HI,
\tREG_A6XX_UCHE_FILTER_CNTL, REG_A6XX_UCHE_CACHE_WAYS, REG_A6XX_UCHE_MODE_CNTL, REG_A6XX_RB_NC_MODE_CNTL,
\tREG_A6XX_TPL1_NC_MODE_CNTL, REG_A6XX_SP_NC_MODE_CNTL, REG_A6XX_PC_DBG_ECO_CNTL, REG_A6XX_RB_CONTEXT_SWITCH_GMEM_SAVE_RESTORE,
};

static const u32 k7_pwrup_tail[] = {
\tREG_A6XX_RBBM_GBIF_CLIENT_QOS_CNTL, K7_CP_PROTECT(47), REG_A6XX_TPL1_BICUBIC_WEIGHTS_TABLE_0, REG_A6XX_TPL1_BICUBIC_WEIGHTS_TABLE_1,
\tREG_A6XX_TPL1_BICUBIC_WEIGHTS_TABLE_2, REG_A6XX_TPL1_BICUBIC_WEIGHTS_TABLE_3, REG_A6XX_TPL1_BICUBIC_WEIGHTS_TABLE_4,
};

struct k7_cpu_gpu_lock {
\tu32 flag_ucode;
\tu32 flag_kmd;
\tu32 turn;
\tu16 list_length;
\tu16 list_offset;
};

static void k7_pwrup_add(struct msm_gpu *gpu, u32 **dest,
\t\t\t const u32 *regs, int count)
{
\tint i;

\tfor (i = 0; i < count; i++) {
\t\t*((*dest)++) = regs[i];
\t\t*((*dest)++) = gpu_read(gpu, regs[i]);
\t}
}

static int k7_a620_pwrup_prepare(struct msm_gpu *gpu,
\t\t\t\t  struct a6xx_gpu *a6xx_gpu)
{
\tstruct k7_cpu_gpu_lock *lock;
\tu32 *dest;
\tint n1 = ARRAY_SIZE(k7_pwrup_ifpc);
\tint n2 = ARRAY_SIZE(k7_pwrup_main);
\tint n3 = ARRAY_SIZE(k7_pwrup_tail);

\tif (!a6xx_gpu->pwrup_bo) {
\t\ta6xx_gpu->pwrup = msm_gem_kernel_new_locked(gpu->dev, PAGE_SIZE,
\t\t\tMSM_BO_UNCACHED | MSM_BO_MAP_PRIV, gpu->aspace,
\t\t\t&a6xx_gpu->pwrup_bo, &a6xx_gpu->pwrup_iova);
\t\tif (IS_ERR(a6xx_gpu->pwrup)) {
\t\t\tint ret = PTR_ERR(a6xx_gpu->pwrup);
\t\t\ta6xx_gpu->pwrup = NULL;
\t\t\tdev_err(&gpu->pdev->dev, "K7GPU: pwrup alloc fail %d\\n", ret);
\t\t\treturn ret;
\t\t}
\t}
\tmemset(a6xx_gpu->pwrup, 0, PAGE_SIZE);
\tlock = (struct k7_cpu_gpu_lock *)a6xx_gpu->pwrup;
\tdest = (u32 *)(lock + 1);
\tk7_pwrup_add(gpu, &dest, k7_pwrup_ifpc, n1);
\tk7_pwrup_add(gpu, &dest, k7_pwrup_main, n2);
\tk7_pwrup_add(gpu, &dest, k7_pwrup_tail, n3);
\tlock->list_length = (n1 + n2 + n3) * 2;
\tlock->list_offset = n1 * 2;
\twmb();
\tdev_err(&gpu->pdev->dev,
\t\t"K7GPU: pwrup entries=%d len=%u off=%u iova=%llx\\n",
\t\tn1 + n2 + n3, lock->list_length, lock->list_offset,
\t\t(unsigned long long)a6xx_gpu->pwrup_iova);
\treturn 0;
}

static void k7_cp_fail_dump(struct msm_gpu *gpu, struct msm_ringbuffer *ring)
{
\tstruct a6xx_gpu *a6xx_gpu = to_a6xx_gpu(to_adreno_gpu(gpu));
\tstruct a6xx_gmu *gmu = &a6xx_gpu->gmu;
\tbool gx_on = a6xx_gmu_gx_is_on(gmu);
\tu32 rptr = 0xdeadbeef;
\tu32 shadow0 = a6xx_gpu->shadow ? a6xx_gpu->shadow[0] : 0xdeadbeef;

\tif (gx_on)
\t\trptr = gpu_read(gpu, REG_A6XX_CP_RB_RPTR);

\tif (k7gpu_ops & 8) {
\t\tdev_err(&gpu->pdev->dev,
\t\t\t"K7GPU: fail gx_on=%d rptr_reg=%08x shadow0=%08x wptr=%u sp=%08x gmu pwr=%08x intr=%08x ao=%08x cgc=%08x/%08x/%08x wfi=%08x rpmh=%08x\\n",
\t\t\tgx_on, rptr, shadow0, (u32)(ring->next - ring->start),
\t\t\tgmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS),
\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_CX_GMU_RPMH_POWER_STATE),
\t\t\tgmu_read(gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO),
\t\t\tgmu_read(gmu, REG_A6XX_GMU_AO_HOST_INTERRUPT_STATUS),
\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_MODE_CNTL),
\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_DELAY_CNTL),
\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_HYST_CNTL),
\t\t\tgmu_read(gmu, REG_A6XX_GMU_CX_GMU_WFI_CONFIG),
\t\t\tgmu_read(gmu, REG_A6XX_GMU_RPMH_CTRL));
\t}

\tif (!gx_on)
\t\treturn;

\tdev_err(&gpu->pdev->dev,
\t\t"K7GPU: gpu rb_base=%08x rb_cntl=%08x wptr_reg=%08x sqe_cntl=%08x apriv=%08x sqe_base=%08x status=%08x int0=%08x mask=%08x prot_status=%08x\\n",
\t\tgpu_read(gpu, REG_A6XX_CP_RB_BASE),
\t\tgpu_read(gpu, REG_A6XX_CP_RB_CNTL),
\t\tgpu_read(gpu, REG_A6XX_CP_RB_WPTR),
\t\tgpu_read(gpu, REG_A6XX_CP_SQE_CNTL),
\t\tgpu_read(gpu, REG_A6XX_CP_APRIV_CNTL),
\t\tgpu_read(gpu, REG_A6XX_CP_SQE_INSTR_BASE_LO),
\t\tgpu_read(gpu, REG_A6XX_RBBM_STATUS),
\t\tgpu_read(gpu, REG_A6XX_RBBM_INT_0_STATUS),
\t\tgpu_read(gpu, REG_A6XX_RBBM_INT_0_MASK),
\t\tgpu_read(gpu, REG_A6XX_CP_PROTECT_STATUS));
}

static int k7_a620_cp_init(struct msm_gpu *gpu)
{
\tstruct msm_ringbuffer *ring = gpu->rb[0];
\tstruct a6xx_gpu *a6xx_gpu = to_a6xx_gpu(to_adreno_gpu(gpu));
\tint ret;

\tret = k7_a620_pwrup_prepare(gpu, a6xx_gpu);
\tif (ret)
\t\treturn ret;

\tOUT_PKT7(ring, CP_ME_INIT, 11);
\tOUT_RING(ring, 0x0000016b);
\tOUT_RING(ring, 0x00000003);
\tOUT_RING(ring, 0x20000000);
\tOUT_RING(ring, 0x00000000);
\tOUT_RING(ring, 0x00000002);
\tOUT_RING(ring, lower_32_bits(a6xx_gpu->pwrup_iova));
\tOUT_RING(ring, upper_32_bits(a6xx_gpu->pwrup_iova));
\tOUT_RING(ring, 0x00000000);
\tOUT_RING(ring, 0x00000000);
\tOUT_RING(ring, 0x00000000);
\tOUT_RING(ring, 0x00000000);

\ta6xx_flush(gpu, ring);
\tif (a6xx_idle(gpu, ring))
\t\treturn 0;
\tk7_cp_fail_dump(gpu, ring);
\treturn -EINVAL;
}
static int a6xx_cp_init(struct msm_gpu *gpu)
{
\tstruct msm_ringbuffer *ring = gpu->rb[0];
""")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\tOUT_PKT7(ring, CP_ME_INIT, 8);
""",
         """\tif (adreno_is_a620(to_adreno_gpu(gpu)) && !(k7gpu_ops & 64))
\t\treturn k7_a620_cp_init(gpu);

\tOUT_PKT7(ring, CP_ME_INIT, 8);
""")

    # A620 UBWC matches vendor DT: highest-bank-bit=14, ubwc-mode=3, min-access-length=32
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\tif (adreno_is_a650(adreno_gpu)) {
\t\t/* TODO: get ddr type from bootloader and use 2 for LPDDR4 */
\t\tlower_bit = 3;
\t\tamsbc = 1;
\t\trgb565_predicator = 1;
\t\tuavflagprd_inv = 2;
\t}

\tgpu_write(gpu, REG_A6XX_RB_NC_MODE_CNTL,""",
         """\tif (adreno_is_a620(adreno_gpu)) {
\t\tgpu_write(gpu, REG_A6XX_RB_NC_MODE_CNTL, 0x00000012);
\t\tgpu_write(gpu, REG_A6XX_TPL1_NC_MODE_CNTL, 0x00000002);
\t\tgpu_write(gpu, REG_A6XX_SP_NC_MODE_CNTL, 0x00000022);
\t\tgpu_write(gpu, REG_A6XX_UCHE_MODE_CNTL, 0x00200000);
\t\treturn;
\t}

\tif (adreno_is_a650(adreno_gpu)) {
\t\t/* TODO: get ddr type from bootloader and use 2 for LPDDR4 */
\t\tlower_bit = 3;
\t\tamsbc = 1;
\t\trgb565_predicator = 1;
\t\tuavflagprd_inv = 2;
\t}

\tgpu_write(gpu, REG_A6XX_RB_NC_MODE_CNTL,""")

    # A620 vendor protection table overwrite / optional disable (bit5)
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\t/* Enable expanded apriv for targets that support it */
\tif (gpu->hw_apriv) {""",
         """\tif (adreno_is_a620(adreno_gpu)) {
\t\tif (k7gpu_ops & 32) {
\t\t\tgpu_write(gpu, REG_A6XX_CP_PROTECT_CNTL, 0x00000000);
\t\t\tdev_err(&gpu->pdev->dev, "K7GPU: CP_PROTECT disabled\\n");
\t\t} else {
\t\t\tk7_a620_cp_protect(gpu);
\t\t}
\t}

\t/* Enable expanded apriv for targets that support it */
\tif (gpu->hw_apriv) {""")

    # A620 get_rptr reads real CP_RB_RPTR register by default (bit8 restores shadow)
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\tif (adreno_gpu->base.hw_apriv || a6xx_gpu->has_whereami)
\t\treturn a6xx_gpu->shadow[ring->id];
""",
         """\tif (adreno_is_a620(adreno_gpu) && !(k7gpu_ops & 256))
\t\treturn ring->memptrs->rptr = gpu_read(gpu, REG_A6XX_CP_RB_RPTR);

\tif (adreno_gpu->base.hw_apriv || a6xx_gpu->has_whereami)
\t\treturn a6xx_gpu->shadow[ring->id];
""")

    # K7 r126: keep GPU SMMU TBU vote clock on (vendor gmu smmu_vote clock)
    edit(root, "drivers/clk/qcom/gpucc-sm7250.c",
         """\tregmap_update_bits(regmap, 0x1098, mask, value);

\treturn qcom_cc_really_probe(pdev, &gpu_cc_sm7250_desc, regmap);""",
         """\tregmap_update_bits(regmap, 0x1098, mask, value);

\t/* K7 r126: keep GPU SMMU TBU vote clock enabled */
\tregmap_update_bits(regmap, 0x5000, 0x1, 0x1);

\treturn qcom_cc_really_probe(pdev, &gpu_cc_sm7250_desc, regmap);""")

    # ------------------------------------------------------------------ display
    # SM7250 MDSS/DPU 6.1 + DSI 6G v2 host + 7nm PHY + dispcc + panel backport
    for dst, src in (
        ("include/dt-bindings/clock/qcom,dispcc-sm7250.h", "qcom,dispcc-sm7250.h"),
        ("drivers/clk/qcom/dispcc-sm7250.c", "dispcc-sm7250.c"),
        ("drivers/gpu/drm/panel/panel-samsung-ams644va04.c", "panel-samsung-ams644va04.c"),
        ("drivers/gpu/drm/msm/disp/dpu1/dpu_6_1_sm7250.h", "dpu_6_1_sm7250.h"),
    ):
        dstp = os.path.join(root, dst)
        if not os.path.exists(dstp):
            with open(os.path.join(FILES, src), encoding="utf-8") as f:
                data = f.read()
            with open(dstp, "w", encoding="utf-8") as f:
                f.write(data)

    # clk: SM_DISPCC_7250
    edit(root, "drivers/clk/qcom/Kconfig", "config SM_GPUCC_8150\n",
         """config SM_DISPCC_7250
\ttristate "SM7250 Display Clock Controller"
\tdepends on SM_GCC_7250
\tselect QCOM_GDSC
\thelp
\t  Support for the display clock controller on SM7250 devices.
\t  Say Y if you want to support display devices and functionality such
\t  as splash screen.

config SM_GPUCC_8150
""")
    edit(root, "drivers/clk/qcom/Makefile",
         "obj-$(CONFIG_SM_GPUCC_7250) += gpucc-sm7250.o\n",
         "obj-$(CONFIG_SM_GPUCC_7250) += gpucc-sm7250.o\n"
         "obj-$(CONFIG_SM_DISPCC_7250) += dispcc-sm7250.o\n")

    # drm panel: Samsung AMS644VA04 (K7 1080x2400 AMOLED)
    edit(root, "drivers/gpu/drm/panel/Kconfig", "config DRM_PANEL_SAMSUNG_S6D16D0\n",
         """config DRM_PANEL_SAMSUNG_AMS644VA04
\ttristate "Samsung AMS644VA04 AMOLED panel"
\tdepends on OF
\tdepends on DRM_MIPI_DSI
\tdepends on BACKLIGHT_CLASS_DEVICE
\thelp
\t  Say Y if you want to enable support for the Samsung AMS644VA04
\t  1080x2400 AMOLED panel found on OPPO K7 (PCLM50).

config DRM_PANEL_SAMSUNG_S6D16D0
""")
    edit(root, "drivers/gpu/drm/panel/Makefile",
         "obj-$(CONFIG_DRM_PANEL_SAMSUNG_S6D16D0) += panel-samsung-s6d16d0.o\n",
         "obj-$(CONFIG_DRM_PANEL_SAMSUNG_AMS644VA04) += panel-samsung-ams644va04.o\n"
         "obj-$(CONFIG_DRM_PANEL_SAMSUNG_S6D16D0) += panel-samsung-s6d16d0.o\n")

    # DPU 6.1 catalog: version + handler
    edit(root, "drivers/gpu/drm/msm/disp/dpu1/dpu_hw_catalog.h",
         "#define DPU_HW_VER_600\tDPU_HW_VER(6, 0, 0) /* sm8250 */\n",
         "#define DPU_HW_VER_600\tDPU_HW_VER(6, 0, 0) /* sm8250 */\n"
         "#define DPU_HW_VER_610\tDPU_HW_VER(6, 1, 0) /* sm7250 */\n")
    edit(root, "drivers/gpu/drm/msm/disp/dpu1/dpu_hw_catalog.c",
         "static const struct dpu_mdss_hw_cfg_handler cfg_handler[] = {",
         "#include \"dpu_6_1_sm7250.h\"\n\n"
         "static const struct dpu_mdss_hw_cfg_handler cfg_handler[] = {")
    edit(root, "drivers/gpu/drm/msm/disp/dpu1/dpu_hw_catalog.c",
         "\t{ .hw_rev = DPU_HW_VER_620, .cfg_init = sc7180_cfg_init},\n",
         "\t{ .hw_rev = DPU_HW_VER_620, .cfg_init = sc7180_cfg_init},\n"
         "\t{ .hw_rev = DPU_HW_VER_610, .cfg_init = sm7250_cfg_init},\n")

    # DPU KMS / MDSS
    edit(root, "drivers/gpu/drm/msm/disp/dpu1/dpu_kms.c",
         "\t{ .compatible = \"qcom,sc7180-dpu\", },\n",
         "\t{ .compatible = \"qcom,sc7180-dpu\", },\n"
         "\t{ .compatible = \"qcom,sm7250-dpu\", },\n")
    edit(root, "drivers/gpu/drm/msm/disp/dpu1/dpu_mdss.c",
         "\tcase DPU_HW_VER_620:\n\t\twritel_relaxed(0x1e, dpu_mdss->mmio + UBWC_STATIC);\n\t\tbreak;\n",
         "\tcase DPU_HW_VER_610:\n"
         "\tcase DPU_HW_VER_620:\n\t\twritel_relaxed(0x1e, dpu_mdss->mmio + UBWC_STATIC);\n\t\tbreak;\n")

    # msm_drv: KMS_DPU match + child population
    edit(root, "drivers/gpu/drm/msm/msm_drv.c",
         "\t    of_device_is_compatible(dev->of_node, \"qcom,sc7180-mdss\")) {\n",
         "\t    of_device_is_compatible(dev->of_node, \"qcom,sc7180-mdss\") ||\n"
         "\t    of_device_is_compatible(dev->of_node, \"qcom,sm7250-mdss\")) {\n")
    edit(root, "drivers/gpu/drm/msm/msm_drv.c",
         "\t{ .compatible = \"qcom,sc7180-mdss\", .data = (void *)KMS_DPU },\n",
         "\t{ .compatible = \"qcom,sc7180-mdss\", .data = (void *)KMS_DPU },\n"
         "\t{ .compatible = \"qcom,sm7250-mdss\", .data = (void *)KMS_DPU },\n")

    # DSI host: optional SM7250 byte/pixel reparent to DSI PHY PLL
    edit(root, "drivers/gpu/drm/msm/dsi/dsi_host.c",
         "\tstruct clk *byte_intf_clk;\n",
         "\tstruct clk *byte_intf_clk;\n"
         "\tstruct clk *byte_src_mux;\n"
         "\tstruct clk *byte_pll_clk;\n"
         "\tstruct clk *pixel_src_mux;\n"
         "\tstruct clk *pixel_pll_clk;\n")
    edit(root, "drivers/gpu/drm/msm/dsi/dsi_host.c",
         """int dsi_clk_init_6g_v2(struct msm_dsi_host *msm_host)
{
\tstruct platform_device *pdev = msm_host->pdev;
\tint ret = 0;

\tmsm_host->byte_intf_clk = msm_clk_get(pdev, "byte_intf");
\tif (IS_ERR(msm_host->byte_intf_clk)) {
\t\tret = PTR_ERR(msm_host->byte_intf_clk);
\t\tpr_err("%s: can't find byte_intf clock. ret=%d\\n",
\t\t\t__func__, ret);
\t}

\treturn ret;
}
""",
         """int dsi_clk_init_6g_v2(struct msm_dsi_host *msm_host)
{
\tstruct platform_device *pdev = msm_host->pdev;
\tint ret = 0;

\tmsm_host->byte_intf_clk = msm_clk_get(pdev, "byte_intf");
\tif (IS_ERR(msm_host->byte_intf_clk)) {
\t\tret = PTR_ERR(msm_host->byte_intf_clk);
\t\tpr_err("%s: can't find byte_intf clock. ret=%d\\n",
\t\t\t__func__, ret);
\t\treturn ret;
\t}

\t/*
\t * SM7250: optional dispcc byte/pixel source muxes and DSI PHY PLL
\t * outputs.  When present, reparent the muxes to the PHY PLL before
\t * setting link rates (mirrors downstream/vendor clock tree).
\t */
\tmsm_host->byte_src_mux = msm_clk_get(pdev, "byte_src");
\tif (IS_ERR(msm_host->byte_src_mux)) {
\t\tif (PTR_ERR(msm_host->byte_src_mux) == -EPROBE_DEFER)
\t\t\treturn -EPROBE_DEFER;
\t\tmsm_host->byte_src_mux = NULL;
\t}
\tmsm_host->byte_pll_clk = msm_clk_get(pdev, "dsi_pll_byte");
\tif (IS_ERR(msm_host->byte_pll_clk)) {
\t\tif (PTR_ERR(msm_host->byte_pll_clk) == -EPROBE_DEFER)
\t\t\treturn -EPROBE_DEFER;
\t\tmsm_host->byte_pll_clk = NULL;
\t}
\tmsm_host->pixel_src_mux = msm_clk_get(pdev, "pixel_src");
\tif (IS_ERR(msm_host->pixel_src_mux)) {
\t\tif (PTR_ERR(msm_host->pixel_src_mux) == -EPROBE_DEFER)
\t\t\treturn -EPROBE_DEFER;
\t\tmsm_host->pixel_src_mux = NULL;
\t}
\tmsm_host->pixel_pll_clk = msm_clk_get(pdev, "dsi_pll_pixel");
\tif (IS_ERR(msm_host->pixel_pll_clk)) {
\t\tif (PTR_ERR(msm_host->pixel_pll_clk) == -EPROBE_DEFER)
\t\t\treturn -EPROBE_DEFER;
\t\tmsm_host->pixel_pll_clk = NULL;
\t}

\treturn ret;
}
""")
    edit(root, "drivers/gpu/drm/msm/dsi/dsi_host.c",
         """int dsi_link_clk_set_rate_6g(struct msm_dsi_host *msm_host)
{
\tint ret;

\tDBG("Set clk rates: pclk=%d, byteclk=%d",
\t\tmsm_host->mode->clock, msm_host->byte_clk_rate);

\tret = dev_pm_opp_set_rate(&msm_host->pdev->dev,
""",
         """int dsi_link_clk_set_rate_6g(struct msm_dsi_host *msm_host)
{
\tint ret;

\tDBG("Set clk rates: pclk=%d, byteclk=%d",
\t\tmsm_host->mode->clock, msm_host->byte_clk_rate);

\t/* SM7250: route byte/pixel source muxes to the DSI PHY PLL outputs */
\tif (msm_host->byte_src_mux && msm_host->byte_pll_clk) {
\t\tret = clk_set_parent(msm_host->byte_src_mux,
\t\t\t\t     msm_host->byte_pll_clk);
\t\tif (ret)
\t\t\tpr_warn("%s: failed to reparent byte_src to DSI PLL (%d), continuing\\n",
\t\t\t\t__func__, ret);
\t}
\tif (msm_host->pixel_src_mux && msm_host->pixel_pll_clk) {
\t\tret = clk_set_parent(msm_host->pixel_src_mux,
\t\t\t\t     msm_host->pixel_pll_clk);
\t\tif (ret) {
\t\t\tpr_err("%s: failed to reparent pixel_src to DSI PLL, %d\\n",
\t\t\t       __func__, ret);
\t\t\treturn ret;
\t\t}
\t}

\tret = dev_pm_opp_set_rate(&msm_host->pdev->dev,
""")

    edit(root, "drivers/gpu/drm/msm/dsi/dsi_host.c",
         "\tret = clk_set_rate(msm_host->pixel_clk, msm_host->pixel_clk_rate);\n",
         """\t/*
\t * SM7250 DSI PHY: dsi0_phy_pll_out_dsiclk comes from pclk_mux
\t * (bit_clk by default) divided by div_7_4.  The bootloader does
\t * not leave a rate that matches clk_pixel_ops' 3/8,2/9,4/9,1/1
\t * fractions, so clk_set_rate(pixel_clk) returns -EINVAL.
\t * Force the PHY pixel mux to bit_clk (= byte_clk*8 = pclk*6 for
\t * 4-lane RGB888) and divide it by 6 to produce pclk exactly,
\t * then let dispcc PCLK0 RCG pass it through at 1/1.
\t */
\tif (msm_host->pixel_pll_clk) {
\t\tstruct clk *pclk_mux = clk_get_parent(msm_host->pixel_pll_clk);
\t\tstruct clk *bit_clk = msm_host->byte_pll_clk ?
\t\t\tclk_get_parent(msm_host->byte_pll_clk) : NULL;

\t\tif (pclk_mux && bit_clk) {
\t\t\tret = clk_set_parent(pclk_mux, bit_clk);
\t\t\tif (ret)
\t\t\t\tpr_err("%s: failed to select bit_clk for dsiclk, %d\\n",
\t\t\t\t       __func__, ret);
\t\t}
\t\tret = clk_set_rate(msm_host->pixel_pll_clk,
\t\t\t\t   msm_host->pixel_clk_rate);
\t\tif (ret) {
\t\t\tpr_err("%s: failed to set dsiclk divider, %d\\n",
\t\t\t       __func__, ret);
\t\t\treturn ret;
\t\t}
\t\tpr_info("%s: dsiclk=%lu pclk_req=%u bit_clk=%lu\\n", __func__,
\t\t\tclk_get_rate(msm_host->pixel_pll_clk),
\t\t\tmsm_host->pixel_clk_rate,
\t\t\tbit_clk ? clk_get_rate(bit_clk) : 0);
\t}

\tret = clk_set_rate(msm_host->pixel_clk, msm_host->pixel_clk_rate);
""")

    # arm-smmu-qcom: treat sm7250 mdss as a direct (identity) SMMU client like sc7180
    edit(root, "drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c",
         "\t{ .compatible = \"qcom,sc7180-mdss\" },\n",
         "\t{ .compatible = \"qcom,sc7180-mdss\" },\n"
         "\t{ .compatible = \"qcom,sm7250-mdss\" },\n")


    # r50: panel clock fix only (no DSI debug prints)
    p = os.path.join(root, "drivers/gpu/drm/panel/panel-samsung-ams644va04.c")
    if os.path.exists(p):
        ps = open(p, encoding="utf-8").read()
        if "196700160" in ps:
            open(p, "w", encoding="utf-8").write(ps.replace("196700160", "196700"))


    # r51: qcom-wdt has no way to signal HW_RUNNING in 5.10; bootloader arms
    # APSS watchdog and resets around 40s. Mark it running so watchdog core
    # (WATCHDOG_HANDLE_BOOT_ENABLED=y) auto-pings before userspace opens it.
    edit(root, "drivers/watchdog/qcom-wdt.c",
         "#include <linux/bits.h>\n",
         "#include <linux/bits.h>\n#include <linux/bitops.h>\n")
    edit(root, "drivers/watchdog/qcom-wdt.c",
         "\tif (readl(wdt_addr(wdt, WDT_STS)) & 1)\n\t\twdt->wdd.bootstatus = WDIOF_CARDRESET;\n",
         "\tif (readl(wdt_addr(wdt, WDT_STS)) & 1)\n\t\twdt->wdd.bootstatus = WDIOF_CARDRESET;\n"
         "\t/* K7: keep bootloader-armed APSS watchdog fed by kernel core */\n"
         "\tset_bit(WDOG_HW_RUNNING, &wdt->wdd.status);\n"
         "\t/* K7 r53: disable bootloader-armed APSS watchdog and report regs */\n"
         "\tpr_info(\"K7WDT: sts=%x en=%x\\n\", readl(wdt_addr(wdt, WDT_STS)), readl(wdt_addr(wdt, WDT_EN)));\n"
         "\twritel(0, wdt_addr(wdt, WDT_EN));\n"
         "\tpr_info(\"K7WDT: disabled en=%x\\n\", readl(wdt_addr(wdt, WDT_EN)));\n")



    # ------------------------------------------------------------ K7DBG breadcrumbs
    def k7add(rel, old, new):
        p = os.path.join(root, rel)
        try:
            if not os.path.exists(p):
                print("K7DBG MISS file", rel); return
            s = open(p, encoding="utf-8").read()
            if "K7DBG" in s and new[:80] in s:
                return
            if old not in s:
                print("K7DBG MISS anchor", rel, repr(old[:60])); return
            open(p, "w", encoding="utf-8").write(s.replace(old, new, 1))
            print("K7DBG patched", rel)
        except Exception as e:
            print("K7DBG ERROR", rel, e)

    # --- panel driver
    P = "drivers/gpu/drm/panel/panel-samsung-ams644va04.c"
    k7add(P,
        "\tfor (i = 0; i < ARRAY_SIZE(ams644va04_supply_names); i++) {\n\t\tret = regulator_enable(ctx->supplies[i].consumer);\n",
        "\tfor (i = 0; i < ARRAY_SIZE(ams644va04_supply_names); i++) {\n"
        "\t\tpr_info(\"K7DBG: panel regulator %d enable start\\n\", i);\n"
        "\t\tret = regulator_enable(ctx->supplies[i].consumer);\n"
        "\t\tpr_info(\"K7DBG: panel regulator %d enable done ret=%d\\n\", i, ret);\n")
    k7add(P,
        "\tret = ams644va04_supplies_enable(ctx);\n\tif (ret)\n\t\treturn ret;\n",
        "\tpr_info(\"K7DBG: panel_prepare entry\\n\");\n"
        "\tret = ams644va04_supplies_enable(ctx);\n"
        "\tpr_info(\"K7DBG: panel supplies done ret=%d\\n\", ret);\n"
        "\tif (ret)\n\t\treturn ret;\n")
    k7add(P,
        "\tams644va04_reset(ctx);\n\tret = ams644va04_send_on(ctx);\n",
        "\tpr_info(\"K7DBG: panel reset start\\n\");\n"
        "\tams644va04_reset(ctx);\n"
        "\tpr_info(\"K7DBG: panel reset done; send_on start\\n\");\n"
        "\tret = ams644va04_send_on(ctx);\n"
        "\tpr_info(\"K7DBG: panel send_on done ret=%d\\n\", ret);\n")
    k7add(P,
        "\tret = mipi_dsi_dcs_exit_sleep_mode(ctx->dsi);\n",
        "\tpr_info(\"K7DBG: send_on exit_sleep start\\n\");\n"
        "\tret = mipi_dsi_dcs_exit_sleep_mode(ctx->dsi);\n"
        "\tpr_info(\"K7DBG: send_on exit_sleep done ret=%d\\n\", ret);\n")
    k7add(P,
        "\tret = mipi_dsi_dcs_set_display_on(ctx->dsi);\n",
        "\tpr_info(\"K7DBG: send_on display_on start\\n\");\n"
        "\tret = mipi_dsi_dcs_set_display_on(ctx->dsi);\n"
        "\tpr_info(\"K7DBG: send_on display_on done ret=%d\\n\", ret);\n")

    # --- msm_drv: around reset and fbdev init
    M = "drivers/gpu/drm/msm/msm_drv.c"
    k7add(M,
        "\tdrm_mode_config_reset(ddev);\n",
        "\tpr_info(\"K7DBG: drm_mode_config_reset start\\n\");\n"
        "\tdrm_mode_config_reset(ddev);\n"
        "\tpr_info(\"K7DBG: drm_mode_config_reset done\\n\");\n")
    k7add(M,
        "\t\tpriv->fbdev = msm_fbdev_init(ddev);\n",
        "\t\tpr_info(\"K7DBG: msm_fbdev_init start\\n\");\n"
        "\t\tpriv->fbdev = msm_fbdev_init(ddev);\n"
        "\t\tpr_info(\"K7DBG: msm_fbdev_init done fbdev=%px\\n\", priv->fbdev);\n")

    # --- msm_atomic commit tail
    A = "drivers/gpu/drm/msm/msm_atomic.c"
    k7add(A,
        "\ttrace_msm_atomic_commit_tail_start(async, crtc_mask);\n\n\tkms->funcs->enable_commit(kms);\n",
        "\ttrace_msm_atomic_commit_tail_start(async, crtc_mask);\n"
        "\tpr_info(\"K7DBG: commit_tail start async=%d mask=%x\\n\", async, crtc_mask);\n\n"
        "\tpr_info(\"K7DBG: enable_commit start\\n\");\n"
        "\tkms->funcs->enable_commit(kms);\n"
        "\tpr_info(\"K7DBG: enable_commit done\\n\");\n")
    k7add(A,
        "\tmutex_lock(&kms->commit_lock);\n\n\t/*\n\t * Now that there is no in-progress flush, prepare the\n",
        "\tpr_info(\"K7DBG: pre-wait_flush done; locking commit_lock\\n\");\n"
        "\tmutex_lock(&kms->commit_lock);\n"
        "\tpr_info(\"K7DBG: commit_lock held\\n\");\n\n\t/*\n\t * Now that there is no in-progress flush, prepare the\n")
    k7add(A,
        "\tkms->funcs->prepare_commit(kms, state);\n",
        "\tpr_info(\"K7DBG: prepare_commit start\\n\");\n"
        "\tkms->funcs->prepare_commit(kms, state);\n"
        "\tpr_info(\"K7DBG: prepare_commit done\\n\");\n")
    k7add(A,
        "\tdrm_atomic_helper_commit_modeset_disables(dev, state);\n",
        "\tpr_info(\"K7DBG: modeset_disables start\\n\");\n"
        "\tdrm_atomic_helper_commit_modeset_disables(dev, state);\n"
        "\tpr_info(\"K7DBG: modeset_disables done\\n\");\n")
    k7add(A,
        "\tdrm_atomic_helper_commit_planes(dev, state, 0);\n",
        "\tpr_info(\"K7DBG: commit_planes start\\n\");\n"
        "\tdrm_atomic_helper_commit_planes(dev, state, 0);\n"
        "\tpr_info(\"K7DBG: commit_planes done\\n\");\n")
    k7add(A,
        "\tdrm_atomic_helper_commit_modeset_enables(dev, state);\n",
        "\tpr_info(\"K7DBG: modeset_enables start\\n\");\n"
        "\tdrm_atomic_helper_commit_modeset_enables(dev, state);\n"
        "\tpr_info(\"K7DBG: modeset_enables done\\n\");\n")
    k7add(A,
        "\tkms->funcs->flush_commit(kms, crtc_mask);\n\tmutex_unlock(&kms->commit_lock);\n",
        "\tpr_info(\"K7DBG: flush_commit start\\n\");\n"
        "\tkms->funcs->flush_commit(kms, crtc_mask);\n"
        "\tpr_info(\"K7DBG: flush_commit done\\n\");\n"
        "\tmutex_unlock(&kms->commit_lock);\n")
    k7add(A,
        "\ttrace_msm_atomic_wait_flush_finish(crtc_mask);\n\n\tvblank_put(kms, crtc_mask);\n\n\tmutex_lock(&kms->commit_lock);\n\tkms->funcs->complete_commit(kms, crtc_mask);\n\tmutex_unlock(&kms->commit_lock);\n\tkms->funcs->disable_commit(kms);\n\n\tdrm_atomic_helper_commit_hw_done(state);\n",
        "\ttrace_msm_atomic_wait_flush_finish(crtc_mask);\n"
        "\tpr_info(\"K7DBG: post-wait_flush done\\n\");\n\n"
        "\tvblank_put(kms, crtc_mask);\n\n"
        "\tmutex_lock(&kms->commit_lock);\n"
        "\tpr_info(\"K7DBG: complete_commit start\\n\");\n"
        "\tkms->funcs->complete_commit(kms, crtc_mask);\n"
        "\tpr_info(\"K7DBG: complete_commit done\\n\");\n"
        "\tmutex_unlock(&kms->commit_lock);\n"
        "\tpr_info(\"K7DBG: disable_commit start\\n\");\n"
        "\tkms->funcs->disable_commit(kms);\n"
        "\tpr_info(\"K7DBG: disable_commit done\\n\");\n\n"
        "\tdrm_atomic_helper_commit_hw_done(state);\n"
        "\tpr_info(\"K7DBG: commit_tail hw_done\\n\");\n")

    # --- dpu_kms
    K = "drivers/gpu/drm/msm/disp/dpu1/dpu_kms.c"
    k7add(K,
        "static void dpu_kms_enable_commit(struct msm_kms *kms)\n{\n\tstruct dpu_kms *dpu_kms = to_dpu_kms(kms);\n\tpm_runtime_get_sync(&dpu_kms->pdev->dev);\n}\n",
        "static void dpu_kms_enable_commit(struct msm_kms *kms)\n{\n\tstruct dpu_kms *dpu_kms = to_dpu_kms(kms);\n"
        "\tpr_info(\"K7DBG: dpu_kms_enable_commit pm_get start\\n\");\n"
        "\tpm_runtime_get_sync(&dpu_kms->pdev->dev);\n"
        "\tpr_info(\"K7DBG: dpu_kms_enable_commit pm_get done\\n\");\n}\n")
    k7add(K,
        "static void dpu_kms_disable_commit(struct msm_kms *kms)\n{\n\tstruct dpu_kms *dpu_kms = to_dpu_kms(kms);\n\tpm_runtime_put_sync(&dpu_kms->pdev->dev);\n}\n",
        "static void dpu_kms_disable_commit(struct msm_kms *kms)\n{\n\tstruct dpu_kms *dpu_kms = to_dpu_kms(kms);\n"
        "\tpr_info(\"K7DBG: dpu_kms_disable_commit pm_put start\\n\");\n"
        "\tpm_runtime_put_sync(&dpu_kms->pdev->dev);\n"
        "\tpr_info(\"K7DBG: dpu_kms_disable_commit pm_put done\\n\");\n}\n")
    k7add(K,
        "\t/* Call prepare_commit for all affected encoders */\n",
        "\tpr_info(\"K7DBG: dpu_kms_prepare_commit entry\\n\");\n"
        "\t/* Call prepare_commit for all affected encoders */\n")
    k7add(K,
        "\t\ttrace_dpu_kms_commit(DRMID(crtc));\n\t\tdpu_crtc_commit_kickoff(crtc);\n",
        "\t\tpr_info(\"K7DBG: dpu_kms_flush_commit crtc=%d kickoff start\\n\", crtc->base.id);\n"
        "\t\ttrace_dpu_kms_commit(DRMID(crtc));\n"
        "\t\tdpu_crtc_commit_kickoff(crtc);\n"
        "\t\tpr_info(\"K7DBG: dpu_kms_flush_commit crtc=%d kickoff done\\n\", crtc->base.id);\n")
    k7add(K,
        "\t\ttrace_dpu_kms_wait_for_commit_done(DRMID(crtc));\n\t\tret = dpu_encoder_wait_for_event(encoder, MSM_ENC_COMMIT_DONE);\n",
        "\t\tpr_info(\"K7DBG: wait_for_commit_done crtc=%d event start\\n\", crtc->base.id);\n"
        "\t\ttrace_dpu_kms_wait_for_commit_done(DRMID(crtc));\n"
        "\t\tret = dpu_encoder_wait_for_event(encoder, MSM_ENC_COMMIT_DONE);\n"
        "\t\tpr_info(\"K7DBG: wait_for_commit_done crtc=%d event ret=%d\\n\", crtc->base.id, ret);\n")

    # --- dpu_crtc
    C = "drivers/gpu/drm/msm/disp/dpu1/dpu_crtc.c"
    k7add(C,
        "\tpm_runtime_get_sync(crtc->dev->dev);\n\n\tDRM_DEBUG_KMS(\"crtc%d\\n\", crtc->base.id);\n",
        "\tpr_info(\"K7DBG: dpu_crtc_enable crtc=%d entry, pm_get start\\n\", crtc->base.id);\n"
        "\tpm_runtime_get_sync(crtc->dev->dev);\n"
        "\tpr_info(\"K7DBG: dpu_crtc_enable crtc=%d pm_get done\\n\", crtc->base.id);\n\n"
        "\tDRM_DEBUG_KMS(\"crtc%d\\n\", crtc->base.id);\n")
    k7add(C,
        "\t/* Enable/restore vblank irq handling */\n\tdrm_crtc_vblank_on(crtc);\n}\n",
        "\t/* Enable/restore vblank irq handling */\n\tdrm_crtc_vblank_on(crtc);\n"
        "\tpr_info(\"K7DBG: dpu_crtc_enable crtc=%d done\\n\", crtc->base.id);\n}\n")
    k7add(C,
        "\tDPU_ATRACE_BEGIN(\"crtc_commit\");\n",
        "\tpr_info(\"K7DBG: dpu_crtc_commit_kickoff entry crtc=%d\\n\", crtc->base.id);\n"
        "\tDPU_ATRACE_BEGIN(\"crtc_commit\");\n")
    k7add(C,
        "\tdrm_for_each_encoder_mask(encoder, crtc->dev,\n\t\t\t\t  crtc->state->encoder_mask)\n\t\tdpu_encoder_prepare_for_kickoff(encoder);\n",
        "\tpr_info(\"K7DBG: crtc prepare_for_kickoff start\\n\");\n"
        "\tdrm_for_each_encoder_mask(encoder, crtc->dev,\n\t\t\t\t  crtc->state->encoder_mask)\n"
        "\t\tdpu_encoder_prepare_for_kickoff(encoder);\n"
        "\tpr_info(\"K7DBG: crtc prepare_for_kickoff done\\n\");\n")
    k7add(C,
        "\tdrm_for_each_encoder_mask(encoder, crtc->dev, crtc->state->encoder_mask)\n\t\tdpu_encoder_kickoff(encoder);\n",
        "\tpr_info(\"K7DBG: crtc encoder_kickoff start\\n\");\n"
        "\tdrm_for_each_encoder_mask(encoder, crtc->dev, crtc->state->encoder_mask)\n"
        "\t\tdpu_encoder_kickoff(encoder);\n"
        "\tpr_info(\"K7DBG: crtc encoder_kickoff done\\n\");\n")

    # --- dpu_encoder virt
    E = "drivers/gpu/drm/msm/disp/dpu1/dpu_encoder.c"
    k7add(E,
        "\tmutex_lock(&dpu_enc->enc_lock);\n\tcur_mode = &dpu_enc->base.crtc->state->adjusted_mode;\n",
        "\tpr_info(\"K7DBG: dpu_encoder_virt_enable entry\\n\");\n"
        "\tmutex_lock(&dpu_enc->enc_lock);\n"
        "\tpr_info(\"K7DBG: dpu_encoder_virt_enable lock held\\n\");\n"
        "\tcur_mode = &dpu_enc->base.crtc->state->adjusted_mode;\n")
    k7add(E,
        "\tdpu_enc->enabled = true;\n\nout:\n\tmutex_unlock(&dpu_enc->enc_lock);\n}\n",
        "\tdpu_enc->enabled = true;\n"
        "\tpr_info(\"K7DBG: dpu_encoder_virt_enable done\\n\");\n\n"
        "out:\n\tmutex_unlock(&dpu_enc->enc_lock);\n}\n")
    k7add(E,
        "\t/* prepare for next kickoff, may include waiting on previous kickoff */\n",
        "\tpr_info(\"K7DBG: dpu_encoder_prepare_for_kickoff entry\\n\");\n"
        "\t/* prepare for next kickoff, may include waiting on previous kickoff */\n")
    k7add(E,
        "\tdpu_encoder_resource_control(drm_enc, DPU_ENC_RC_EVENT_KICKOFF);\n\n\t/* if any phys needs reset, reset all phys, in-order */\n",
        "\tpr_info(\"K7DBG: dpu_encoder_prepare_for_kickoff phys done\\n\");\n"
        "\tdpu_encoder_resource_control(drm_enc, DPU_ENC_RC_EVENT_KICKOFF);\n"
        "\tpr_info(\"K7DBG: dpu_encoder_prepare_for_kickoff rc done\\n\");\n\n"
        "\t/* if any phys needs reset, reset all phys, in-order */\n")
    k7add(E,
        "\t/* All phys encs are ready to go, trigger the kickoff */\n\t_dpu_encoder_kickoff_phys(dpu_enc);\n",
        "\tpr_info(\"K7DBG: dpu_encoder_kickoff phys start\\n\");\n"
        "\t/* All phys encs are ready to go, trigger the kickoff */\n"
        "\t_dpu_encoder_kickoff_phys(dpu_enc);\n"
        "\tpr_info(\"K7DBG: dpu_encoder_kickoff phys done\\n\");\n")
    k7add(E,
        "\t/* allow phys encs to handle any post-kickoff business */\n",
        "\tpr_info(\"K7DBG: dpu_encoder_kickoff post start\\n\");\n"
        "\t/* allow phys encs to handle any post-kickoff business */\n")

    # --- dpu_encoder_phys_vid
    V = "drivers/gpu/drm/msm/disp/dpu1/dpu_encoder_phys_vid.c"
    k7add(V,
        "\tctl = phys_enc->hw_ctl;\n\n\tDPU_DEBUG_VIDENC(phys_enc, \"\\n\");\n",
        "\tpr_info(\"K7DBG: phys_vid_enable entry\\n\");\n"
        "\tctl = phys_enc->hw_ctl;\n\n\tDPU_DEBUG_VIDENC(phys_enc, \"\\n\");\n")
    k7add(V,
        "\t/* ctl_flush & timing engine enable will be triggered by framework */\n",
        "\tpr_info(\"K7DBG: phys_vid_enable done\\n\");\n"
        "\t/* ctl_flush & timing engine enable will be triggered by framework */\n")
    k7add(V,
        "\tctl = phys_enc->hw_ctl;\n\tif (!ctl->ops.wait_reset_status)\n\t\treturn;\n",
        "\tpr_info(\"K7DBG: phys_vid_prepare_for_kickoff entry\\n\");\n"
        "\tctl = phys_enc->hw_ctl;\n"
        "\tif (!ctl->ops.wait_reset_status)\n\t\treturn;\n"
        "\tpr_info(\"K7DBG: phys_vid wait_reset_status start\\n\");\n")
    k7add(V,
        "\trc = ctl->ops.wait_reset_status(ctl);\n",
        "\trc = ctl->ops.wait_reset_status(ctl);\n"
        "\tpr_info(\"K7DBG: phys_vid wait_reset_status done rc=%d\\n\", rc);\n")
    k7add(V,
        "\tif (phys_enc->enable_state == DPU_ENC_ENABLING) {\n\t\ttrace_dpu_enc_phys_vid_post_kickoff",
        "\tpr_info(\"K7DBG: phys_vid_post_kickoff state=%d\\n\", phys_enc->enable_state);\n"
        "\tif (phys_enc->enable_state == DPU_ENC_ENABLING) {\n\t\ttrace_dpu_enc_phys_vid_post_kickoff")

    # --- dsi manager bridge pre_enable
    S = "drivers/gpu/drm/msm/dsi/dsi_manager.c"
    k7add(S,
        "\tret = dsi_mgr_phy_enable(id, phy_shared_timings);\n\tif (ret)\n\t\tgoto phy_en_fail;\n",
        "\tpr_info(\"K7DBG: dsi bridge_pre_enable start id=%d panel=%d\\n\", id, panel != NULL);\n"
        "\tret = dsi_mgr_phy_enable(id, phy_shared_timings);\n"
        "\tpr_info(\"K7DBG: dsi phy_enable done ret=%d\\n\", ret);\n"
        "\tif (ret)\n\t\tgoto phy_en_fail;\n")
    k7add(S,
        "\tret = msm_dsi_host_power_on(host, &phy_shared_timings[id], is_dual_dsi);\n",
        "\tpr_info(\"K7DBG: dsi host_power_on start\\n\");\n"
        "\tret = msm_dsi_host_power_on(host, &phy_shared_timings[id], is_dual_dsi);\n"
        "\tpr_info(\"K7DBG: dsi host_power_on done ret=%d\\n\", ret);\n")
    k7add(S,
        "\tif (panel) {\n\t\tret = drm_panel_prepare(panel);\n",
        "\tpr_info(\"K7DBG: drm_panel_prepare start\\n\");\n"
        "\tif (panel) {\n\t\tret = drm_panel_prepare(panel);\n"
        "\t\tpr_info(\"K7DBG: drm_panel_prepare done ret=%d\\n\", ret);\n")
    k7add(S,
        "\tret = msm_dsi_host_enable(host);\n\tif (ret) {\n",
        "\tpr_info(\"K7DBG: dsi host_enable start\\n\");\n"
        "\tret = msm_dsi_host_enable(host);\n"
        "\tpr_info(\"K7DBG: dsi host_enable done ret=%d\\n\", ret);\n"
        "\tif (ret) {\n")

    # --- dsi host power_on / enable / tx
    H = "drivers/gpu/drm/msm/dsi/dsi_host.c"
    k7add(H,
        "\tmutex_lock(&msm_host->dev_mutex);\n\tif (msm_host->power_on) {\n",
        "\tpr_info(\"K7DBG: host_power_on entry\\n\");\n"
        "\tmutex_lock(&msm_host->dev_mutex);\n"
        "\tpr_info(\"K7DBG: host_power_on dev_mutex locked\\n\");\n"
        "\tif (msm_host->power_on) {\n")
    k7add(H,
        "\tmsm_dsi_sfpb_config(msm_host, true);\n\n\tret = dsi_host_regulator_enable(msm_host);\n",
        "\tpr_info(\"K7DBG: host_power_on regulators start\\n\");\n"
        "\tmsm_dsi_sfpb_config(msm_host, true);\n\n"
        "\tret = dsi_host_regulator_enable(msm_host);\n"
        "\tpr_info(\"K7DBG: host_power_on regulators done ret=%d\\n\", ret);\n")
    k7add(H,
        "\tpm_runtime_get_sync(&msm_host->pdev->dev);\n\tret = cfg_hnd->ops->link_clk_set_rate(msm_host);\n",
        "\tpr_info(\"K7DBG: host_power_on pm_get start\\n\");\n"
        "\tpm_runtime_get_sync(&msm_host->pdev->dev);\n"
        "\tpr_info(\"K7DBG: host_power_on link_clk_set_rate start\\n\");\n"
        "\tret = cfg_hnd->ops->link_clk_set_rate(msm_host);\n"
        "\tpr_info(\"K7DBG: host_power_on link_clk_set_rate done ret=%d\\n\", ret);\n")
    k7add(H,
        "\tif (!ret)\n\t\tret = cfg_hnd->ops->link_clk_enable(msm_host);\n",
        "\tif (!ret)\n\t\tret = cfg_hnd->ops->link_clk_enable(msm_host);\n"
        "\tpr_info(\"K7DBG: host_power_on link_clk_enable done ret=%d\\n\", ret);\n")
    k7add(H,
        "\tmsm_host->power_on = true;\n\tmutex_unlock(&msm_host->dev_mutex);\n",
        "\tpr_info(\"K7DBG: host_power_on done\\n\");\n"
        "\tmsm_host->power_on = true;\n\tmutex_unlock(&msm_host->dev_mutex);\n")
    k7add(H,
        "int msm_dsi_host_enable(struct mipi_dsi_host *host)\n{\n\tstruct msm_dsi_host *msm_host = to_msm_dsi_host(host);\n\n\tdsi_op_mode_config(msm_host,\n",
        "int msm_dsi_host_enable(struct mipi_dsi_host *host)\n{\n\tstruct msm_dsi_host *msm_host = to_msm_dsi_host(host);\n\n"
        "\tpr_info(\"K7DBG: msm_dsi_host_enable entry\\n\");\n"
        "\tdsi_op_mode_config(msm_host,\n")
    k7add(H,
        "\tmsm_host->enabled = true;\n\treturn 0;\n}\n",
        "\tmsm_host->enabled = true;\n"
        "\tpr_info(\"K7DBG: msm_dsi_host_enable done\\n\");\n"
        "\treturn 0;\n}\n")
    k7add(H,
        "\tret = dsi_cmd_dma_tx(msm_host, len);\n\tif (ret < len) {\n",
        "\tpr_info(\"K7DBG: dsi_cmd_dma_tx start type=%x len=%d\\n\", msg->type, len);\n"
        "\tret = dsi_cmd_dma_tx(msm_host, len);\n"
        "\tpr_info(\"K7DBG: dsi_cmd_dma_tx done ret=%d len=%d\\n\", ret, len);\n"
        "\tif (ret < len) {\n")

    # --- r61: msm_fbdev init/create breadcrumbs
    F = "drivers/gpu/drm/msm/msm_fbdev.c"
    k7add(F,
        "\tdrm_fb_helper_prepare(dev, helper, &msm_fb_helper_funcs);\n",
        "\tpr_info(\"K7DBG: fbdev prepare start\\n\");\n"
        "\tdrm_fb_helper_prepare(dev, helper, &msm_fb_helper_funcs);\n"
        "\tpr_info(\"K7DBG: fbdev prepare done\\n\");\n")
    k7add(F,
        "\tret = drm_fb_helper_init(dev, helper);\n",
        "\tpr_info(\"K7DBG: fbdev helper_init start\\n\");\n"
        "\tret = drm_fb_helper_init(dev, helper);\n"
        "\tpr_info(\"K7DBG: fbdev helper_init done ret=%d\\n\", ret);\n")
    k7add(F,
        "\tdrm_fb_helper_remove_conflicting_framebuffers(NULL, \"msm\", false);\n",
        "\tpr_info(\"K7DBG: fbdev remove_conflict start\\n\");\n"
        "\tdrm_fb_helper_remove_conflicting_framebuffers(NULL, \"msm\", false);\n"
        "\tpr_info(\"K7DBG: fbdev remove_conflict done\\n\");\n")
    k7add(F,
        "\tret = drm_fb_helper_initial_config(helper, 32);\n",
        "\tpr_info(\"K7DBG: fbdev initial_config start\\n\");\n"
        "\tret = drm_fb_helper_initial_config(helper, 32);\n"
        "\tpr_info(\"K7DBG: fbdev initial_config done ret=%d\\n\", ret);\n")
    k7add(F,
        "\tfb = msm_alloc_stolen_fb(dev, sizes->surface_width,\n",
        "\tpr_info(\"K7DBG: fbdev create enter\\n\");\n"
        "\tfb = msm_alloc_stolen_fb(dev, sizes->surface_width,\n")
    k7add(F,
        "\tif (IS_ERR(fb)) {\n\t\tDRM_DEV_ERROR(dev->dev, \"failed to allocate fb\\n\");\n\t\treturn PTR_ERR(fb);\n\t}\n",
        "\tif (IS_ERR(fb)) {\n\t\tDRM_DEV_ERROR(dev->dev, \"failed to allocate fb\\n\");\n\t\treturn PTR_ERR(fb);\n\t}\n"
        "\tpr_info(\"K7DBG: fbdev stolen_fb allocated\\n\");\n")
    k7add(F,
        "\tret = msm_gem_get_and_pin_iova(bo, priv->kms->aspace, &paddr);\n",
        "\tpr_info(\"K7DBG: fbdev pin_iova start\\n\");\n"
        "\tret = msm_gem_get_and_pin_iova(bo, priv->kms->aspace, &paddr);\n"
        "\tpr_info(\"K7DBG: fbdev pin_iova done ret=%d\\n\", ret);\n")
    k7add(F,
        "\tmutex_unlock(&dev->struct_mutex);\n\n\treturn 0;\n",
        "\tmutex_unlock(&dev->struct_mutex);\n"
        "\tpr_info(\"K7DBG: fbdev create done\\n\");\n\n\treturn 0;\n")

    # --- r61: drm fb helper probe/register breadcrumbs
    D = "drivers/gpu/drm/drm_fb_helper.c"
    k7add(D,
        "\tmutex_lock(&fb_helper->lock);\n\tret = __drm_fb_helper_initial_config_and_unlock(fb_helper, bpp_sel);\n",
        "\tpr_info(\"K7DBG: fb_initial_config entry\\n\");\n"
        "\tmutex_lock(&fb_helper->lock);\n"
        "\tret = __drm_fb_helper_initial_config_and_unlock(fb_helper, bpp_sel);\n"
        "\tpr_info(\"K7DBG: fb_initial_config done ret=%d\\n\", ret);\n")
    k7add(D,
        "\tdrm_client_modeset_probe(&fb_helper->client, width, height);\n\tret = drm_fb_helper_single_fb_probe(fb_helper, bpp_sel);\n",
        "\tpr_info(\"K7DBG: modeset_probe start w=%u h=%u\\n\", width, height);\n"
        "\tdrm_client_modeset_probe(&fb_helper->client, width, height);\n"
        "\tpr_info(\"K7DBG: modeset_probe done\\n\");\n"
        "\tret = drm_fb_helper_single_fb_probe(fb_helper, bpp_sel);\n"
        "\tpr_info(\"K7DBG: single_fb_probe done ret=%d\\n\", ret);\n")
    k7add(D,
        "\tint best_depth = 0;\n\n\tmemset(&sizes, 0, sizeof(struct drm_fb_helper_surface_size));\n",
        "\tint best_depth = 0;\n\n"
        "\tpr_info(\"K7DBG: single_fb_probe entry\\n\");\n"
        "\tmem"
        "set(&sizes, 0, sizeof(struct drm_fb_helper_surface_size));\n")
    k7add(D,
        "\tret = (*fb_helper->funcs->fb_probe)(fb_helper, &sizes);\n\tif (ret < 0)\n\t\treturn ret;\n",
        "\tpr_info(\"K7DBG: fb_probe call start\\n\");\n"
        "\tret = (*fb_helper->funcs->fb_probe)(fb_helper, &sizes);\n"
        "\tpr_info(\"K7DBG: fb_probe call done ret=%d\\n\", ret);\n"
        "\tif (ret < 0)\n\t\treturn ret;\n")
    k7add(D,
        "\tret = register_framebuffer(info);\n",
        "\tpr_info(\"K7DBG: register_framebuffer start\\n\");\n"
        "\tret = register_framebuffer(info);\n"
        "\tpr_info(\"K7DBG: register_framebuffer done ret=%d\\n\", ret);\n")
    k7add(D,
        "int drm_fb_helper_set_par(struct fb_info *info)\n{\n",
        "int drm_fb_helper_set_par(struct fb_info *info)\n{\n"
        "\tpr_info(\"K7DBG: fb_set_par entry\\n\");\n")

    # --- r61: drm_client_modeset commit breadcrumbs
    C = "drivers/gpu/drm/drm_client_modeset.c"
    k7add(C,
        "int drm_client_modeset_probe(struct drm_client_dev *client, unsigned int width, unsigned int height)\n{\n",
        "int drm_client_modeset_probe(struct drm_client_dev *client, unsigned int width, unsigned int height)\n{\n"
        "\tpr_info(\"K7DBG: client_modeset_probe entry\\n\");\n")
    k7add(C,
        "int drm_client_modeset_commit_locked(struct drm_client_dev *client)\n{\n",
        "int drm_client_modeset_commit_locked(struct drm_client_dev *client)\n{\n"
        "\tpr_info(\"K7DBG: client_modeset_commit_locked entry\\n\");\n")
    k7add(C,
        "\tif (drm_drv_uses_atomic_modeset(dev))\n\t\tret = drm_client_modeset_commit_atomic(client, true, false);\n\telse\n\t\tret = drm_client_modeset_commit_legacy(client);\n",
        "\tpr_info(\"K7DBG: client_modeset_commit_locked atomic start\\n\");\n"
        "\tif (drm_drv_uses_atomic_modeset(dev)) {\n\t\tret = drm_client_modeset_commit_atomic(client, true, false);\n"
        "\t\tpr_info(\"K7DBG: client_modeset_commit_locked atomic done ret=%d\\n\", ret);\n"
        "\t} else {\n\t\tret = drm_client_modeset_commit_legacy(client);\n\t}\n")
    k7add(C,
        "static int drm_client_modeset_commit_atomic(struct drm_client_dev *client, bool active, bool check)\n{\n",
        "static int drm_client_modeset_commit_atomic(struct drm_client_dev *client, bool active, bool check)\n{\n"
        "\tpr_info(\"K7DBG: commit_atomic entry active=%d check=%d\\n\", active, check);\n")
    k7add(C,
        "\tif (check)\n\t\tret = drm_atomic_check_only(state);\n\telse\n\t\tret = drm_atomic_commit(state);\n",
        "\tpr_info(\"K7DBG: commit_atomic states built, check=%d\\n\", check);\n"
        "\tif (check)\n\t\tret = drm_atomic_check_only(state);\n\telse\n"
        "\t{\n\t\tpr_info(\"K7DBG: drm_atomic_commit start\\n\");\n"
        "\t\tret = drm_atomic_commit(state);\n"
        "\t\tpr_info(\"K7DBG: drm_atomic_commit done ret=%d\\n\", ret);\n\t}\n")

    # --- r61: drm_atomic core check/commit breadcrumbs
    T = "drivers/gpu/drm/drm_atomic.c"
    k7add(T,
        "int drm_atomic_check_only(struct drm_atomic_state *state)\n{\n",
        "int drm_atomic_check_only(struct drm_atomic_state *state)\n{\n"
        "\tpr_info(\"K7DBG: atomic_check_only entry\\n\");\n")
    k7add(T,
        "\tif (config->funcs->atomic_check) {\n\t\tret = config->funcs->atomic_check(state->dev, state);\n",
        "\tpr_info(\"K7DBG: atomic driver_check start\\n\");\n"
        "\tif (config->funcs->atomic_check) {\n\t\tret = config->funcs->atomic_check(state->dev, state);\n"
        "\t\tpr_info(\"K7DBG: atomic driver_check done ret=%d\\n\", ret);\n")
    k7add(T,
        "\treturn 0;\n}\nEXPORT_SYMBOL(drm_atomic_check_only);\n",
        "\tpr_info(\"K7DBG: atomic_check_only done ret=%d\\n\", ret);\n"
        "\treturn 0;\n}\nEXPORT_SYMBOL(drm_atomic_check_only);\n")
    k7add(T,
        "int drm_atomic_commit(struct drm_atomic_state *state)\n{\n",
        "int drm_atomic_commit(struct drm_atomic_state *state)\n{\n"
        "\tpr_info(\"K7DBG: drm_atomic_commit core entry\\n\");\n")
    k7add(T,
        "\treturn config->funcs->atomic_commit(state->dev, state, false);\n}\nEXPORT_SYMBOL(drm_atomic_commit);\n",
        "\tpr_info(\"K7DBG: atomic_helper_commit call start\\n\");\n"
        "\t{ int __r = config->funcs->atomic_commit(state->dev, state, false);\n"
        "\t  pr_info(\"K7DBG: atomic_helper_commit call done ret=%d\\n\", __r);\n"
        "\t  return __r; }\n}\nEXPORT_SYMBOL(drm_atomic_commit);\n")

    # --- r61: drm_atomic_helper check/commit stages
    U = "drivers/gpu/drm/drm_atomic_helper.c"
    k7add(U,
        "int drm_atomic_helper_check(struct drm_device *dev,\n\t\t\t    struct drm_atomic_state *state)\n{\n\tint ret;\n\n\tret = drm_atomic_helper_check_modeset(dev, state);\n",
        "int drm_atomic_helper_check(struct drm_device *dev,\n\t\t\t    struct drm_atomic_state *state)\n{\n\tint ret;\n\n"
        "\tpr_info(\"K7DBG: helper_check entry\\n\");\n"
        "\tret = drm_atomic_helper_check_modeset(dev, state);\n"
        "\tpr_info(\"K7DBG: helper_check_modeset done ret=%d\\n\", ret);\n")
    k7add(U,
        "\tret = drm_atomic_helper_check_planes(dev, state);\n\tif (ret)\n\t\treturn ret;\n",
        "\tpr_info(\"K7DBG: helper_check_planes start\\n\");\n"
        "\tret = drm_atomic_helper_check_planes(dev, state);\n"
        "\tpr_info(\"K7DBG: helper_check_planes done ret=%d\\n\", ret);\n"
        "\tif (ret)\n\t\treturn ret;\n")
    k7add(U,
        "int drm_atomic_helper_commit(struct drm_device *dev,\n\t\t\t     struct drm_atomic_state *state,\n\t\t\t     bool nonblock)\n{\n\tint ret;\n",
        "int drm_atomic_helper_commit(struct drm_device *dev,\n\t\t\t     struct drm_atomic_state *state,\n\t\t\t     bool nonblock)\n{\n\tint ret;\n\n"
        "\tpr_info(\"K7DBG: helper_commit entry nonblock=%d\\n\", nonblock);\n")
    k7add(U,
        "\tret = drm_atomic_helper_setup_commit(state, nonblock);\n\tif (ret)\n\t\treturn ret;\n",
        "\tpr_info(\"K7DBG: helper_commit setup_commit start\\n\");\n"
        "\tret = drm_atomic_helper_setup_commit(state, nonblock);\n"
        "\tpr_info(\"K7DBG: helper_commit setup_commit done ret=%d\\n\", ret);\n"
        "\tif (ret)\n\t\treturn ret;\n")
    k7add(U,
        "\tret = drm_atomic_helper_prepare_planes(dev, state);\n\tif (ret)\n\t\treturn ret;\n",
        "\tpr_info(\"K7DBG: helper_commit prepare_planes start\\n\");\n"
        "\tret = drm_atomic_helper_prepare_planes(dev, state);\n"
        "\tpr_info(\"K7DBG: helper_commit prepare_planes done ret=%d\\n\", ret);\n"
        "\tif (ret)\n\t\treturn ret;\n")
    k7add(U,
        "\tif (!nonblock) {\n\t\tret = drm_atomic_helper_wait_for_fences(dev, state, true);\n",
        "\tif (!nonblock) {\n"
        "\t\tpr_info(\"K7DBG: helper_commit wait_fences start\\n\");\n"
        "\t\tret = drm_atomic_helper_wait_for_fences(dev, state, true);\n"
        "\t\tpr_info(\"K7DBG: helper_commit wait_fences done ret=%d\\n\", ret);\n")
    k7add(U,
        "\tret = drm_atomic_helper_swap_state(state, true);\n\tif (ret)\n\t\tgoto err;\n",
        "\tpr_info(\"K7DBG: helper_commit swap_state start\\n\");\n"
        "\tret = drm_atomic_helper_swap_state(state, true);\n"
        "\tpr_info(\"K7DBG: helper_commit swap_state done ret=%d\\n\", ret);\n"
        "\tif (ret)\n\t\tgoto err;\n")
    k7add(U,
        "\tif (nonblock)\n\t\tqueue_work(system_unbound_wq, &state->commit_work);\n\telse\n\t\tcommit_tail(state);\n",
        "\tif (nonblock)\n\t\tqueue_work(system_unbound_wq, &state->commit_work);\n\telse\n"
        "\t{\n\t\tpr_info(\"K7DBG: helper_commit direct tail start\\n\");\n"
        "\t\tcommit_tail(state);\n"
        "\t\tpr_info(\"K7DBG: helper_commit direct tail done\\n\");\n\t}\n")

    # --- K7DBG r64_inject: keep console alive through register_framebuffer and trace fbcon
    FB = "drivers/video/fbdev/core/fbmem.c"
    k7add(FB,
        "static bool lockless_register_fb;\n",
        "static bool lockless_register_fb;\n")
    k7add(FB,
        "int\nregister_framebuffer(struct fb_info *fb_info)\n{\n\tint ret;\n\n\tmutex_lock(&registration_lock);\n\tret = do_register_framebuffer(fb_info);\n\tmutex_unlock(&registration_lock);\n\n\treturn ret;\n}\n",
        "int\nregister_framebuffer(struct fb_info *fb_info)\n{\n\tint ret;\n\n"
        "\tpr_info(\"K7DBG: regfb entry node=%d\\n\", fb_info->node);\n"
        "\tmutex_lock(&registration_lock);\n"
        "\tpr_info(\"K7DBG: regfb registration_lock held\\n\");\n"
        "\tret = do_register_framebuffer(fb_info);\n"
        "\tpr_info(\"K7DBG: regfb do_register done ret=%d\\n\", ret);\n"
        "\tmutex_unlock(&registration_lock);\n\n\treturn ret;\n}\n")
    k7add(FB,
        "static int do_register_framebuffer(struct fb_info *fb_info)\n{\n\tint i, ret;\n\tstruct fb_videomode mode;\n\n\tif (fb_check_foreignness(fb_info))\n",
        "static int do_register_framebuffer(struct fb_info *fb_info)\n{\n\tint i, ret;\n\tstruct fb_videomode mode;\n\n"
        "\tpr_info(\"K7DBG: do_regfb entry\\n\");\n"
        "\tif (fb_check_foreignness(fb_info))\n")
    k7add(FB,
        "\t} else\n\t\tfb_init_device(fb_info);\n",
        "\t} else\n\t\tfb_init_device(fb_info);\n"
        "\tpr_info(\"K7DBG: do_regfb device_add done dev=%px\\n\", fb_info->dev);\n")
    k7add(FB,
        "\tif (!lockless_register_fb)\n\t\tconsole_lock();\n\telse\n\t\tatomic_inc(&ignore_console_lock_warning);\n\tlock_fb_info(fb_info);\n\tret = fbcon_fb_registered(fb_info);\n\tunlock_fb_info(fb_info);\n",
        "\tpr_info(\"K7DBG: do_regfb fbcon call lockless=%d\\n\", lockless_register_fb);\n"
        "\tif (!lockless_register_fb)\n\t\tconsole_lock();\n\telse\n\t\tatomic_inc(&ignore_console_lock_warning);\n\tlock_fb_info(fb_info);\n"
        "\tret = fbcon_fb_registered(fb_info);\n"
        "\tpr_info(\"K7DBG: do_regfb fbcon done ret=%d\\n\", ret);\n"
        "\tunlock_fb_info(fb_info);\n")

    FC = "drivers/video/fbdev/core/fbcon.c"
    k7add(FC,
        "int fbcon_fb_registered(struct fb_info *info)\n{\n\tint ret = 0, i, idx;\n\n\tWARN_CONSOLE_UNLOCKED();\n\n\tidx = info->node;\n\tfbcon_select_primary(info);\n",
        "int fbcon_fb_registered(struct fb_info *info)\n{\n\tint ret = 0, i, idx;\n\n"
        "\tpr_info(\"K7DBG: fbcon_registered entry node=%d\\n\", info->node);\n"
        "\tWARN_CONSOLE_UNLOCKED();\n\n\tidx = info->node;\n\tfbcon_select_primary(info);\n"
        "\tpr_info(\"K7DBG: fbcon_registered deferred=%d info_idx=%d\\n\", deferred_takeover, info_idx);\n")
    k7add(FC,
        "\t\tif (info_idx != -1)\n\t\t\tret = do_fbcon_takeover(1);\n",
        "\t\tif (info_idx != -1)\n\t\t{\n\t\t\tpr_info(\"K7DBG: fbcon takeover start\\n\");\n\t\t\tret = do_fbcon_takeover(1);\n"
        "\t\t\tpr_info(\"K7DBG: fbcon takeover done ret=%d\\n\", ret);\n\t\t}\n")
    k7add(FC,
        "static void fbcon_init(struct vc_data *vc, int init)\n{\n\tstruct fb_info *info;\n",
        "static void fbcon_init(struct vc_data *vc, int init)\n{\n\tstruct fb_info *info;\n"
        "\tpr_info(\"K7DBG: fbcon_init vc=%d init=%d\\n\", vc->vc_num, init);\n")
    k7add(FC,
        "\t\t    !(ops->flags & FBCON_FLAGS_INIT)) {\n\t\t\tret = info->fbops->fb_set_par(info);\n\n\t\t\tif (ret)\n",
        "\t\t    !(ops->flags & FBCON_FLAGS_INIT)) {\n"
        "\t\t\tpr_info(\"K7DBG: fbcon_init calling fb_set_par\\n\");\n"
        "\t\t\tret = info->fbops->fb_set_par(info);\n"
        "\t\t\tpr_info(\"K7DBG: fbcon_init fb_set_par done ret=%d\\n\", ret);\n\n\t\t\tif (ret)\n")

    D = "drivers/gpu/drm/drm_fb_helper.c"
    k7add(D,
        "\t__drm_fb_helper_restore_fbdev_mode_unlocked(fb_helper, force);\n\n\treturn 0;\n}\nEXPORT_SYMBOL(drm_fb_helper_set_par);\n",
        "\tpr_info(\"K7DBG: fb_set_par restore start force=%d\\n\", force);\n"
        "\t__drm_fb_helper_restore_fbdev_mode_unlocked(fb_helper, force);\n"
        "\tpr_info(\"K7DBG: fb_set_par restore done\\n\");\n\n\treturn 0;\n}\nEXPORT_SYMBOL(drm_fb_helper_set_par);\n")

    # --- K7DBG r65_inject: skip fbcon takeover (hang happens after fbcon_init -> fb_set_par success)
    FC = "drivers/video/fbdev/core/fbcon.c"
    k7add(FC,
        "int fbcon_fb_registered(struct fb_info *info)\n{\n\tint ret = 0, i, idx;\n\n\tpr_info(\"K7DBG: fbcon_registered entry node=%d\\n\", info->node);\n",
        "int fbcon_fb_registered(struct fb_info *info)\n{\n\tint ret = 0, i, idx;\n\n\tpr_info(\"K7DBG: fbcon_registered entry node=%d\\n\", info->node);\n"
        "\tpr_info(\"K7DBG: r65 skip fbcon takeover\\n\");\n\treturn 0;\n")
    # --- K7DBG r66_inject: force-insert early return (k7add guard skipped it in run31)
    _fbcon_p = os.path.join(root, FC)
    _fbcon_s = open(_fbcon_p, encoding="utf-8").read()
    _fbcon_a = "\tpr_info(\"K7DBG: fbcon_registered entry node=%d\\n\", info->node);\n"
    if "K7DBG: r65 skip fbcon takeover" not in _fbcon_s and _fbcon_a in _fbcon_s:
        _fbcon_s = _fbcon_s.replace(_fbcon_a, _fbcon_a + "\tpr_info(\"K7DBG: r65 skip fbcon takeover\\n\");\n\treturn 0;\n", 1)
        open(_fbcon_p, "w", encoding="utf-8").write(_fbcon_s)
        print("K7DBG r66 forced fbcon skip")
    else:
        print("K7DBG r66 fbcon skip already present or anchor missing")

    # --- K7DBG r67_inject: pinpoint post-fb_set_par hang and caller
    _R67D = "drivers/gpu/drm/drm_fb_helper.c"
    _r67p = os.path.join(root, _R67D)
    _r67s = open(_r67p, encoding="utf-8").read()

    def _r67rep(old, new):
        nonlocal _r67s
        if new in _r67s:
            return
        if old not in _r67s:
            print("K7DBG r67 MISS", repr(old[:70]))
            return
        _r67s = _r67s.replace(old, new, 1)
        print("K7DBG r67 patch ok", repr(new[:50]))

    _r67rep(
        "int drm_fb_helper_set_par(struct fb_info *info)\n{\n\tpr_info(\"K7DBG: fb_set_par entry\\n\");\n",
        "int drm_fb_helper_set_par(struct fb_info *info)\n{\n"
        "\tpr_info(\"K7DBG: r67 fb_set_par entry caller=%pS\\n\", __builtin_return_address(0));\n")
    _r67rep(
        "\tpr_info(\"K7DBG: fb_set_par restore done\\n\");\n\n\treturn 0;\n}\nEXPORT_SYMBOL(drm_fb_helper_set_par);\n",
        "\tpr_info(\"K7DBG: fb_set_par restore done\\n\");\n"
        "\tpr_info(\"K7DBG: r67 fb_set_par before return\\n\");\n\n\treturn 0;\n}\nEXPORT_SYMBOL(drm_fb_helper_set_par);\n")
    _r67rep(
        "\tdo_delayed = fb_helper->delayed_hotplug;\n\tif (do_delayed)\n\t\tfb_helper->delayed_hotplug = false;\n\tmutex_unlock(&fb_helper->lock);\n\n\tif (do_delayed)\n\t\tdrm_fb_helper_hotplug_event(fb_helper);\n\n\treturn ret;\n}\n",
        "\tdo_delayed = fb_helper->delayed_hotplug;\n"
        "\tpr_info(\"K7DBG: r67 restore after commit ret=%d delayed=%d\\n\", ret, do_delayed);\n"
        "\tif (do_delayed)\n\t\tfb_helper->delayed_hotplug = false;\n"
        "\tmutex_unlock(&fb_helper->lock);\n"
        "\tpr_info(\"K7DBG: r67 restore mutex unlocked\\n\");\n"
        "\tif (do_delayed) {\n\t\tpr_info(\"K7DBG: r67 restore call delayed hotplug\\n\");\n"
        "\t\tdrm_fb_helper_hotplug_event(fb_helper);\n"
        "\t\tpr_info(\"K7DBG: r67 restore delayed hotplug done\\n\");\n\t}\n"
        "\tpr_info(\"K7DBG: r67 restore returning ret=%d\\n\", ret);\n\n\treturn ret;\n}\n")
    _r67rep(
        "int drm_fb_helper_hotplug_event(struct drm_fb_helper *fb_helper)\n{\n",
        "int drm_fb_helper_hotplug_event(struct drm_fb_helper *fb_helper)\n{\n"
        "\tpr_info(\"K7DBG: r67 hotplug_event entry caller=%pS\\n\", __builtin_return_address(0));\n")
    _r67rep(
        "\tdrm_client_modeset_probe(&fb_helper->client, fb_helper->fb->width, fb_helper->fb->height);\n\tdrm_setup_crtcs_fb(fb_helper);\n\tmutex_unlock(&fb_helper->lock);\n\n\tdrm_fb_helper_set_par(fb_helper->fbdev);\n\n\treturn 0;\n}\nEXPORT_SYMBOL(drm_fb_helper_hotplug_event);\n",
        "\tpr_info(\"K7DBG: r67 hotplug_event before modeset_probe\\n\");\n"
        "\tdrm_client_modeset_probe(&fb_helper->client, fb_helper->fb->width, fb_helper->fb->height);\n"
        "\tdrm_setup_crtcs_fb(fb_helper);\n\tmutex_unlock(&fb_helper->lock);\n"
        "\tpr_info(\"K7DBG: r67 hotplug_event before set_par\\n\");\n"
        "\tdrm_fb_helper_set_par(fb_helper->fbdev);\n"
        "\tpr_info(\"K7DBG: r67 hotplug_event set_par returned\\n\");\n\n\treturn 0;\n}\nEXPORT_SYMBOL(drm_fb_helper_hotplug_event);\n")
    _r67rep(
        "static int drm_fbdev_fb_open(struct fb_info *info, int user)\n{\n\tstruct drm_fb_helper *fb_helper = info->par;\n",
        "static int drm_fbdev_fb_open(struct fb_info *info, int user)\n{\n\tstruct drm_fb_helper *fb_helper = info->par;\n"
        "\tpr_info(\"K7DBG: r67 fbdev_fb_open user=%d caller=%pS\\n\", user, __builtin_return_address(0));\n")
    open(_r67p, "w", encoding="utf-8").write(_r67s)
    print("K7DBG r67_inject done fb_helper len", len(_r67s))

    k7_r127_diag(root)
    k7_r128_gpufix(root)
    k7_r130_gpufix(root)
    k7_r131_gpufix(root)
    k7_r132_gpufix(root)
    k7_r133_gpufix(root)
    k7_r134_gpufix(root)
    k7_r135_gpufix(root)
    k7_r136_gpufix(root)
    k7_r137_gpufix(root)

    print("OK: SM7250 5.10 patches applied to", root)


def k7_r127_diag(root):
    """K7 r127: instrument GPU/GMU power-up path and GPUCC registers."""
    import os as _os

    def _k7p(rel, pairs):
        p = _os.path.join(root, rel)
        s = open(p, encoding="utf-8", errors="surrogateescape").read()
        for old, new in pairs:
            if new in s:
                print("K7R127 already", rel, repr(new[:60]))
                continue
            n = s.count(old)
            if n != 1:
                raise SystemExit("K7R127 patch count %d for %r in %s" % (n, old[:90], rel))
            s = s.replace(old, new, 1)
        open(p, "w", encoding="utf-8", errors="surrogateescape").write(s)
        print("K7R127 patched", rel, len(s))

    _k7p("drivers/gpu/drm/msm/adreno/a6xx_gmu.c", [
        (
            "\t/* Get the power levels for the GMU and GPU */\n"
            "\ta6xx_gmu_pwrlevels_probe(gmu);\n",
            "\t/* Get the power levels for the GMU and GPU */\n"
            "\t{\n"
            "\t\tint k7pr = a6xx_gmu_pwrlevels_probe(gmu);\n"
            "\t\tint k7n = gmu->nr_gpu_freqs;\n"
            "\t\tint k7m = gmu->nr_gmu_freqs;\n"
            "\t\tdev_err(gmu->dev, \"K7GPU: r127 pwrprobe ret=%d nrgpu=%d nrgmu=%d cur=%d gpu0=%lu gpuN=%lu vote0=%08x voteN=%08x cx0=%08x cxN=%08x\\n\",\n"
            "\t\t\tk7pr, k7n, k7m, gmu->current_perf_index,\n"
            "\t\t\tgmu->gpu_freqs[0], gmu->gpu_freqs[k7n > 1 ? k7n - 1 : 0],\n"
            "\t\t\tgmu->gx_arc_votes[0], gmu->gx_arc_votes[k7n > 1 ? k7n - 1 : 0],\n"
            "\t\t\tgmu->cx_arc_votes[0], gmu->cx_arc_votes[k7m > 1 ? k7m - 1 : 0]);\n"
            "\t\tdev_err(gmu->dev, \"K7GPU: r127 cmdaddr gfx=%x cx=%x mx=%x xo=%x lvl=%u\\n\",\n"
            "\t\t\tcmd_db_read_addr(\"gfx.lvl\"), cmd_db_read_addr(\"cx.lvl\"),\n"
            "\t\t\tcmd_db_read_addr(\"mx.lvl\"), cmd_db_read_addr(\"xo.lvl\"),\n"
            "\t\t\ta6xx_gmu_get_arc_level(&adreno_gpu->base.pdev->dev, gmu->gpu_freqs[k7n > 1 ? k7n - 1 : 0]));\n"
            "\t}\n"
        ),
        (
            "\tgpu_opp = dev_pm_opp_find_freq_exact(&gpu->pdev->dev, gpu_freq, true);\n"
            "\tif (IS_ERR_OR_NULL(gpu_opp))\n"
            "\t\treturn;\n\n"
            "\tgmu->freq = 0; /* so a6xx_gmu_set_freq() doesn't exit early */\n",
            "\tgpu_opp = dev_pm_opp_find_freq_exact(&gpu->pdev->dev, gpu_freq, true);\n"
            "\tdev_err(gmu->dev, \"K7GPU: r127 initial_freq lookup freq=%lu idx=%d opp=%d\\n\",\n"
            "\t\tgpu_freq, gmu->current_perf_index, IS_ERR_OR_NULL(gpu_opp) ? -1 : 0);\n"
            "\tif (IS_ERR_OR_NULL(gpu_opp))\n"
            "\t\treturn;\n\n"
            "\tgmu->freq = 0; /* so a6xx_gmu_set_freq() doesn't exit early */\n"
        ),
        (
            "\tif (pm_runtime_get_if_in_use(gmu->dev) == 0)\n"
            "\t\treturn;\n\n"
            "\tif (!gmu->legacy) {\n"
            "\t\ta6xx_hfi_set_freq(gmu, perf_index);\n"
            "\t\tdev_pm_opp_set_bw(&gpu->pdev->dev, opp);\n"
            "\t\tpm_runtime_put(gmu->dev);\n"
            "\t\treturn;\n"
            "\t}\n",
            "\t{\n"
            "\t\tint k7in = pm_runtime_get_if_in_use(gmu->dev);\n"
            "\t\tdev_err(gmu->dev, \"K7GPU: r127 setfreq gpu=%lu old=%lu idx=%d inuse=%d gx=%08x rpmh=%08x\\n\",\n"
            "\t\t\tgpu_freq, gmu->freq, perf_index, k7in,\n"
            "\t\t\tgmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS),\n"
            "\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_CX_GMU_RPMH_POWER_STATE));\n"
            "\t\tif (k7in == 0)\n"
            "\t\t\treturn;\n"
            "\t}\n\n"
            "\tif (!gmu->legacy) {\n"
            "\t\tint k7ret = a6xx_hfi_set_freq(gmu, perf_index);\n"
            "\t\tdev_err(gmu->dev, \"K7GPU: r127 vote idx=%d ret=%d gx=%08x rpmh=%08x intr=%08x\\n\",\n"
            "\t\t\tperf_index, k7ret,\n"
            "\t\t\tgmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS),\n"
            "\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_CX_GMU_RPMH_POWER_STATE),\n"
            "\t\t\tgmu_read(gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO));\n"
            "\t\tdev_pm_opp_set_bw(&gpu->pdev->dev, opp);\n"
            "\t\tpm_runtime_put(gmu->dev);\n"
            "\t\treturn;\n"
            "\t}\n"
        ),
        (
            "\t/* Set the GPU to the current freq */\n"
            "\ta6xx_gmu_set_initial_freq(gpu, gmu);\n\n"
            "out:\n",
            "\t/* Set the GPU to the current freq */\n"
            "\ta6xx_gmu_set_initial_freq(gpu, gmu);\n"
            "\tdev_err(gmu->dev, \"K7GPU: r127 resume done freq=%lu idx=%d gx=%08x rpmh=%08x intr=%08x\\n\",\n"
            "\t\tgmu->freq, gmu->current_perf_index,\n"
            "\t\tgmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS),\n"
            "\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_CX_GMU_RPMH_POWER_STATE),\n"
            "\t\tgmu_read(gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO));\n\n"
            "out:\n"
        ),
    ])

    _k7p("drivers/gpu/drm/msm/adreno/a6xx_gpu.c", [
        (
            "#include <linux/devfreq.h>\n",
            "#include <linux/devfreq.h>\n#include <linux/io.h>\n"
        ),
        (
            "\t/* Make sure the GMU keeps the GPU on while we set it up */\n"
            "\ta6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);\n\n"
            "\tif ((k7gpu_ops & 1) && a6xx_has_gbif(adreno_gpu)) {\n",
            "\t/* Make sure the GMU keeps the GPU on while we set it up */\n"
            "\t{\n"
            "\t\tint k7oob = a6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);\n"
            "\t\tdev_err(&gpu->pdev->dev, \"K7GPU: r127 oob_gpu ret=%d gx=%08x rpmh=%08x intr=%08x\\n\",\n"
            "\t\t\tk7oob,\n"
            "\t\t\tgmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS),\n"
            "\t\t\tgmu_read(&a6xx_gpu->gmu, REG_A6XX_GPU_GMU_CX_GMU_RPMH_POWER_STATE),\n"
            "\t\t\tgmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO));\n"
            "\t}\n\n"
            "\tif ((k7gpu_ops & 1) && a6xx_has_gbif(adreno_gpu)) {\n"
        ),
    ])


def k7_r128_gpufix(root):
    """K7 r128: fix GPUCC GDSC wait fields + corrected GPUCC/PDC dumps."""
    # Match vendor/mainline GDSC timing:
    # CX rest=2/few=8/clk_dis=8 (vendor qcom,clk-dis-wait-val=8);
    # GX defaults rest=2/few=8/clk_dis=2 (remove our earlier 2/2/2 override).
    edit(root, "drivers/clk/qcom/gpucc-sm7250.c",
         """static struct gdsc gpu_cx_gdsc = {
\t.gdscr = 0x106c,
\t.gds_hw_ctrl = 0x1540,
\t.en_rest_wait_val = 0x2,
\t.en_few_wait_val = 0x2,
\t.clk_dis_wait_val = 0x8,""",
         """static struct gdsc gpu_cx_gdsc = {
\t.gdscr = 0x106c,
\t.gds_hw_ctrl = 0x1540,
\t.en_rest_wait_val = 0x2,
\t.en_few_wait_val = 0x8,
\t.clk_dis_wait_val = 0x8,""")

    edit(root, "drivers/clk/qcom/gpucc-sm7250.c",
         """static struct gdsc gpu_gx_gdsc = {
\t.gdscr = 0x100c,
\t.clamp_io_ctrl = 0x1508,
\t.en_rest_wait_val = 0x2,
\t.en_few_wait_val = 0x2,
\t.clk_dis_wait_val = 0x2,
\t.pd = {""",
         """static struct gdsc gpu_gx_gdsc = {
\t.gdscr = 0x100c,
\t.clamp_io_ctrl = 0x1508,
\t.pd = {""")

    # Add GPUCC/PDC dump helpers before k7_cp_fail_dump.
    anchor = "static void k7_cp_fail_dump(struct msm_gpu *gpu, struct msm_ringbuffer *ring)\n{\n"
    helpers = """static void k7_cc_dump(struct device *dev, const char *tag)
{
\tvoid __iomem *cc = ioremap(0x3d90000, 0x9000);

\tif (!cc)
\t\treturn;
\tdev_err(dev, "K7GPU: r128 %s cc gxgdscr=%08x gxcfg=%08x cxgdscr=%08x cxhw=%08x gxclamp=%08x gxrst=%08x cxrst=%08x gxclk=%08x gxvsen=%08x cxclk=%08x ahb=%08x sleep=%08x smmuvote=%08x\\n",
\t\ttag,
\t\treadl(cc + 0x100c), readl(cc + 0x1010),
\t\treadl(cc + 0x106c), readl(cc + 0x1540),
\t\treadl(cc + 0x1508), readl(cc + 0x1008),
\t\treadl(cc + 0x1068), readl(cc + 0x1064),
\t\treadl(cc + 0x1058), readl(cc + 0x1098),
\t\treadl(cc + 0x1078), readl(cc + 0x1090),
\t\treadl(cc + 0x5000));
\tiounmap(cc);
}

static void k7_pdc_dump(struct device *dev, const char *tag)
{
\tvoid __iomem *pdc = ioremap(0x0b290000, 0x10000);

\tif (!pdc)
\t\treturn;
\tdev_err(dev, "K7GPU: r128 %s pdc t1en=%08x t1a0=%08x t1d0=%08x t1a3=%08x t1d3=%08x t3en=%08x t3a0=%08x t3d0=%08x t3a3=%08x t3d3=%08x en=%08x\\n",
\t\ttag,
\t\treadl(pdc + (0x1573 << 2)),
\t\treadl(pdc + (0x1576 << 2)), readl(pdc + (0x1577 << 2)),
\t\treadl(pdc + ((0x1576 + 12) << 2)), readl(pdc + ((0x1577 + 12) << 2)),
\t\treadl(pdc + (0x15d7 << 2)),
\t\treadl(pdc + (0x15da << 2)), readl(pdc + (0x15db << 2)),
\t\treadl(pdc + ((0x15da + 12) << 2)), readl(pdc + ((0x15db + 12) << 2)),
\t\treadl(pdc + (0x1140 << 2)));
\tiounmap(pdc);
}

"""
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c", anchor, helpers + anchor)

    # Dump before/after OOB GPU_SET (replace r127 oob print block).
    old_oob = """\t/* Make sure the GMU keeps the GPU on while we set it up */
\t{
\t\tint k7oob = a6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);
\t\tdev_err(&gpu->pdev->dev, "K7GPU: r127 oob_gpu ret=%d gx=%08x rpmh=%08x intr=%08x\\n",
\t\t\tk7oob,
\t\t\tgmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS),
\t\t\tgmu_read(&a6xx_gpu->gmu, REG_A6XX_GPU_GMU_CX_GMU_RPMH_POWER_STATE),
\t\t\tgmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO));
\t}
"""
    new_oob = """\t/* Make sure the GMU keeps the GPU on while we set it up */
\t{
\t\tint k7oob;

\t\tk7_cc_dump(&gpu->pdev->dev, "pre");
\t\tk7oob = a6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);
\t\tdev_err(&gpu->pdev->dev, "K7GPU: r128 oob_gpu ret=%d gx=%08x rpmh=%08x intr=%08x\\n",
\t\t\tk7oob,
\t\t\tgmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS),
\t\t\tgmu_read(&a6xx_gpu->gmu, REG_A6XX_GPU_GMU_CX_GMU_RPMH_POWER_STATE),
\t\t\tgmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO));
\t\tk7_cc_dump(&gpu->pdev->dev, "post");
\t\tk7_pdc_dump(&gpu->pdev->dev, "post");
\t}
"""
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c", old_oob, new_oob)

    # At CP timeout failure, dump corrected GPUCC + PDC state.
    old_fail = """\tif (k7gpu_ops & 8) {
\t\tdev_err(&gpu->pdev->dev,
\t\t\t"K7GPU: fail gx_on=%d"""
    new_fail = """\tk7_cc_dump(&gpu->pdev->dev, "fail");
\tk7_pdc_dump(&gpu->pdev->dev, "fail");

\tif (k7gpu_ops & 8) {
\t\tdev_err(&gpu->pdev->dev,
\t\t\t"K7GPU: fail gx_on=%d"""
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c", old_fail, new_fail)

def k7_r129_gpufix(root):
    """K7 r129: vendor A620 order - OOB GPU_SET before HFI START, GX clocks on."""
    hfi = "drivers/gpu/drm/msm/adreno/a6xx_hfi.c"
    edit(root, hfi, "#include <linux/completion.h>\n",
         "#include <linux/completion.h>\n#include <linux/io.h>\n#include <linux/delay.h>\n")
    old = r'''	ret = a6xx_hfi_send_core_fw_start(gmu);
	if (ret)
		return ret;

	/*
	 * Downstream driver sends this in its "a6xx_hw_init" equivalent,
	 * but seems to be no harm in sending it here
	 */
	ret = a6xx_hfi_send_start(gmu);
	if (ret)
		return ret;

	return 0;
}'''
    new = r'''	ret = a6xx_hfi_send_core_fw_start(gmu);
	if (ret)
		return ret;

	/*
	 * K7 r129: vendor A620 order - vote GX boundary clocks on, then raise
	 * OOB GPU_SET BEFORE sending HFI START (instead of in hw_init later).
	 */
	{
		void __iomem *cc = ioremap(0x3d90000, 0x9000);
		u32 gxclk = 0, gxvs = 0, gxgdscr = 0, gxcfg = 0, gxclamp = 0;

		if (cc) {
			gxclk = readl(cc + 0x1064);
			gxvs = readl(cc + 0x1058);
			gxgdscr = readl(cc + 0x100c);
			gxcfg = readl(cc + 0x1010);
			gxclamp = readl(cc + 0x1508);
			dev_err(gmu->dev,
				"K7GPU: r129 hfi pre gxclk=%08x gxvs=%08x gxgdscr=%08x gxcfg=%08x gxclamp=%08x\n",
				gxclk, gxvs, gxgdscr, gxcfg, gxclamp);
			writel(1, cc + 0x1064);
			writel(1, cc + 0x1058);
			udelay(20);
			gxclk = readl(cc + 0x1064);
			gxvs = readl(cc + 0x1058);
			gxgdscr = readl(cc + 0x100c);
			gxcfg = readl(cc + 0x1010);
			iounmap(cc);
		}
		dev_err(gmu->dev,
			"K7GPU: r129 gxclk_en=%08x gxvs_en=%08x gxgdscr=%08x gxcfg=%08x\n",
			gxclk, gxvs, gxgdscr, gxcfg);
		ret = a6xx_gmu_set_oob(gmu, GMU_OOB_GPU_SET);
		dev_err(gmu->dev,
			"K7GPU: r129 pre-hfi oob ret=%d gx=%08x intr=%08x\n",
			ret, gmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS),
			gmu_read(gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO));
		if (ret)
			return ret;
	}

	/*
	 * Downstream driver sends this in its "a6xx_hw_init" equivalent,
	 * but seems to be no harm in sending it here
	 */
	ret = a6xx_hfi_send_start(gmu);
	if (ret)
		return ret;

	dev_err(gmu->dev, "K7GPU: r129 post-hfi start gx=%08x\n",
		gmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS));

	return 0;
}'''
    edit(root, hfi, old, new)

    gpu = "drivers/gpu/drm/msm/adreno/a6xx_gpu.c"
    old2 = r'''		k7_cc_dump(&gpu->pdev->dev, "pre");
		k7oob = a6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);
		dev_err(&gpu->pdev->dev, "K7GPU: r128 oob_gpu ret=%d gx=%08x rpmh=%08x intr=%08x\n",'''
    new2 = r'''		k7_cc_dump(&gpu->pdev->dev, "pre");
		k7oob = 0; /* r129: OOB GPU_SET already raised before HFI START */
		dev_err(&gpu->pdev->dev, "K7GPU: r129 hw_init skip oob_gpu ret=%d gx=%08x rpmh=%08x intr=%08x\n",'''
    edit(root, gpu, old2, new2)

def k7_r130_gpufix(root):
    """K7 r130: restore OOB in hw_init and vote gx_gmu_clk/vsense on around it."""
    gpu = "drivers/gpu/drm/msm/adreno/a6xx_gpu.c"
    edit(root, gpu,
         "#include <linux/io.h>\n",
         "#include <linux/io.h>\n#include <linux/delay.h>\n")

    anchor = "static void k7_cc_dump(struct device *dev, const char *tag)\n"
    helper = r'''static void k7_r130_gxclk(struct device *dev, const char *tag, bool vsense)
{
	void __iomem *cc = ioremap(0x3d90000, 0x9000);
	u32 pre_clk, pre_vs, post_clk, post_vs;

	if (!cc)
		return;
	pre_clk = readl(cc + 0x1064);
	pre_vs = readl(cc + 0x1058);
	writel(1, cc + 0x1064);
	if (vsense)
		writel(1, cc + 0x1058);
	udelay(50);
	post_clk = readl(cc + 0x1064);
	post_vs = readl(cc + 0x1058);
	dev_err(dev,
		"K7GPU: r130 %s gxclk=%08x->%08x gxvs=%08x->%08x gxgdscr=%08x gxcfg=%08x gxclamp=%08x\n",
		tag, pre_clk, post_clk, pre_vs, post_vs,
		readl(cc + 0x100c), readl(cc + 0x1010), readl(cc + 0x1508));
	iounmap(cc);
}

'''
    edit(root, gpu, anchor, helper + anchor)

    old2 = r'''		k7_cc_dump(&gpu->pdev->dev, "pre");
		k7oob = a6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);
		dev_err(&gpu->pdev->dev, "K7GPU: r128 oob_gpu ret=%d gx=%08x rpmh=%08x intr=%08x\n",'''
    new2 = r'''		k7_cc_dump(&gpu->pdev->dev, "pre");
		k7_r130_gxclk(&gpu->pdev->dev, "before_oob", true);
		k7oob = a6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);
		dev_err(&gpu->pdev->dev, "K7GPU: r130 oob_gpu ret=%d gx=%08x rpmh=%08x intr=%08x\n",'''
    edit(root, gpu, old2, new2)

    old3 = r'''			gmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO));
		k7_cc_dump(&gpu->pdev->dev, "post");
		k7_pdc_dump(&gpu->pdev->dev, "post");'''
    new3 = r'''			gmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO));
		k7_r130_gxclk(&gpu->pdev->dev, "after_oob", true);
		dev_err(&gpu->pdev->dev, "K7GPU: r130 after_oob gx=%08x\n",
			gmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS));
		k7_cc_dump(&gpu->pdev->dev, "post");
		k7_pdc_dump(&gpu->pdev->dev, "post");'''
    edit(root, gpu, old3, new3)

def k7_r131_gpufix(root):
    # K7 r131: after OOB, retry GX SPTPRAC controls, AON/GX reset and OOB handshake.
    gpu = "drivers/gpu/drm/msm/adreno/a6xx_gpu.c"

    anchor = "static void k7_cc_dump(struct device *dev, const char *tag)\n"
    helper = r'''static void k7_r131_gxfix(struct msm_gpu *gpu, struct a6xx_gpu *a6xx_gpu)
{
	struct a6xx_gmu *gmu = &a6xx_gpu->gmu;
	struct device *dev = &gpu->pdev->dev;
	void __iomem *cc;
	u32 st, pwr, clk, clamp, rst, old;
	int i, oob;

	st = gmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS);
	pwr = gmu_read(gmu, REG_A6XX_GMU_GX_SPTPRAC_POWER_CONTROL);
	clk = gmu_read(gmu, REG_A6XX_GPU_GMU_GX_SPTPRAC_CLOCK_CONTROL);
	dev_err(dev, "K7GPU: r131 start st=%08x pwr=%08x clk=%08x\n",
		st, pwr, clk);

	/* 1) vendor SPTPRAC power-on control */
	gmu_write(gmu, REG_A6XX_GMU_GX_SPTPRAC_POWER_CONTROL, 0x00778000);
	for (i = 0; i < 50; i++) {
		st = gmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS);
		if (st & 0x8)
			break;
		udelay(100);
	}
	dev_err(dev, "K7GPU: r131 step1 sptprac_pwr st=%08x i=%d pwr=%08x\n",
		st, i,
		gmu_read(gmu, REG_A6XX_GMU_GX_SPTPRAC_POWER_CONTROL));

	/* 2) GX SPTPRAC clock control bit0=1 */
	gmu_rmw(gmu, REG_A6XX_GPU_GMU_GX_SPTPRAC_CLOCK_CONTROL, 0, 1);
	udelay(100);
	st = gmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS);
	dev_err(dev, "K7GPU: r131 step2 sptprac_clk st=%08x clk=%08x\n",
		st, gmu_read(gmu, REG_A6XX_GPU_GMU_GX_SPTPRAC_CLOCK_CONTROL));

	cc = ioremap(0x3d90000, 0x9000);
	if (cc) {
		/* 3) AON reset pulse: clamp_io_ctrl bit4 0->1->0 */
		clamp = readl(cc + 0x1508);
		writel(clamp | 0x10, cc + 0x1508);
		udelay(2);
		writel(clamp & ~0x10, cc + 0x1508);
		udelay(5);
		dev_err(dev, "K7GPU: r131 step3 aon_rst clamp=%08x->%08x gx=%08x gxgdscr=%08x\n",
			clamp, readl(cc + 0x1508),
			gmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS),
			readl(cc + 0x100c));

		/* 4) GX BCR reset pulse: gpucc 0x1008 bit0 1->0 */
		rst = readl(cc + 0x1008);
		writel(rst | 1, cc + 0x1008);
		udelay(2);
		writel(rst & ~1, cc + 0x1008);
		udelay(5);
		dev_err(dev, "K7GPU: r131 step4 gx_bcr rst=%08x->%08x gx=%08x gxcfg=%08x\n",
			rst, readl(cc + 0x1008),
			gmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS),
			readl(cc + 0x1010));

		/* 5) retry gx_gmu_clk and gx_vsense_clk */
		writel(1, cc + 0x1064);
		writel(1, cc + 0x1058);
		udelay(200);
		dev_err(dev, "K7GPU: r131 step5 clk=%08x vs=%08x gxgdscr=%08x gxcfg=%08x gx=%08x\n",
			readl(cc + 0x1064), readl(cc + 0x1058),
			readl(cc + 0x100c), readl(cc + 0x1010),
			gmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS));
		iounmap(cc);
	}

	/* 6) clear and redo OOB GPU_SET handshake */
	old = gmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS);
	a6xx_gmu_clear_oob(gmu, GMU_OOB_GPU_SET);
	udelay(200);
	oob = a6xx_gmu_set_oob(gmu, GMU_OOB_GPU_SET);
	st = gmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS);
	dev_err(dev, "K7GPU: r131 step6 oob ret=%d old=%08x st=%08x\n",
		oob, old, st);
}

'''
    edit(root, gpu, anchor, helper + anchor)

    old_call = r'''		k7_cc_dump(&gpu->pdev->dev, "post");
		k7_pdc_dump(&gpu->pdev->dev, "post");
	}
'''
    new_call = r'''		k7_cc_dump(&gpu->pdev->dev, "post");
		k7_pdc_dump(&gpu->pdev->dev, "post");
		k7_r131_gxfix(gpu, a6xx_gpu);
	}
'''
    edit(root, gpu, old_call, new_call)

def k7_r132_gpufix(root):
    # K7 r132: A620/A623 BCM bandwidth table (cmd-db addresses) + active CN0/DDR vote.
    hfi = "drivers/gpu/drm/msm/adreno/a6xx_hfi.c"

    edit(root, hfi,
         '#include "a6xx_gpu.h"\n',
         '#include "a6xx_gpu.h"\n#include <soc/qcom/cmd-db.h>\n')

    old = r'''	if (adreno_is_a618(adreno_gpu))
		a618_build_bw_table(&msg);
	else if (adreno_is_a640(adreno_gpu))
'''
    new = r'''	if (adreno_is_a620(adreno_gpu)) {
		u32 sh0 = cmd_db_read_addr("SH0");
		u32 mc0 = cmd_db_read_addr("MC0");
		u32 acv = cmd_db_read_addr("ACV");
		u32 cn0 = cmd_db_read_addr("CN0");
		int lv;

		if (!sh0 || !mc0 || !acv || !cn0) {
			dev_err(gmu->dev,
				"K7GPU: r132 cmd-db BCM missing sh0=%x mc0=%x acv=%x cn0=%x\n",
				sh0, mc0, acv, cn0);
			sh0 = sh0 ? sh0 : 0x50000;
			mc0 = mc0 ? mc0 : 0x50004;
			acv = acv ? acv : 0x5007c;
			cn0 = cn0 ? cn0 : 0x500a4;
		}
		dev_err(gmu->dev,
			"K7GPU: r132 bcm sh0=%x mc0=%x acv=%x cn0=%x\n",
			sh0, mc0, acv, cn0);

		/* Level 0: off.  Level 1: active DDR/ACV + CN0 path on. */
		msg.bw_level_num = 2;
		msg.ddr_cmds_num = 3;
		msg.ddr_wait_bitmask = 0x01;
		msg.ddr_cmds_addrs[0] = sh0;
		msg.ddr_cmds_addrs[1] = mc0;
		msg.ddr_cmds_addrs[2] = acv;
		for (lv = 0; lv < 2; lv++) {
			msg.ddr_cmds_data[lv][0] = lv ? 0x60010000 : 0x40000000;
			msg.ddr_cmds_data[lv][1] = lv ? 0x60010000 : 0x40000000;
			msg.ddr_cmds_data[lv][2] = lv ? 0x60000008 : 0x40000000;
		}

		msg.cnoc_cmds_num = 1;
		msg.cnoc_wait_bitmask = 0x01;
		msg.cnoc_cmds_addrs[0] = cn0;
		msg.cnoc_cmds_data[0][0] = 0x40000000;
		msg.cnoc_cmds_data[1][0] = 0x60000001;
	} else if (adreno_is_a618(adreno_gpu))
		a618_build_bw_table(&msg);
	else if (adreno_is_a640(adreno_gpu))
'''
    edit(root, hfi, old, new)

    old = r'''int a6xx_hfi_set_freq(struct a6xx_gmu *gmu, int index)
{
	struct a6xx_hfi_gx_bw_perf_vote_cmd msg = { 0 };

	msg.ack_type = 1; /* blocking */
	msg.freq = index;
	msg.bw = 0; /* TODO: bus scaling */
'''
    new = r'''int a6xx_hfi_set_freq(struct a6xx_gmu *gmu, int index)
{
	struct a6xx_gpu *a6xx_gpu = container_of(gmu, struct a6xx_gpu, gmu);
	struct adreno_gpu *adreno_gpu = &a6xx_gpu->base;
	struct a6xx_hfi_gx_bw_perf_vote_cmd msg = { 0 };

	msg.ack_type = 1; /* blocking */
	msg.freq = index;
	msg.bw = (adreno_is_a620(adreno_gpu) && index > 0) ? 1 : 0;
'''
    edit(root, hfi, old, new)

def k7_r133_gpufix(root):
    # K7 r133: mainline 7.3/vendor missing A620 GMU writes + force hwcg run.
    gmu = "drivers/gpu/drm/msm/adreno/a6xx_gmu.c"
    gpu = "drivers/gpu/drm/msm/adreno/a6xx_gpu.c"

    edit(root, gmu,
         "\tif (adreno_is_a650(adreno_gpu))\n\t\tgmu_write(gmu, REG_A6XX_GPU_GMU_CX_GMU_CX_FAL_INTF, 1);\n",
         "\tif (adreno_is_a650(adreno_gpu)) {\n"
         "\t\tgmu_write(gmu, REG_A6XX_GPU_GMU_CX_GMU_CX_FAL_INTF, 1);\n"
         "\t\tif (adreno_is_a620(adreno_gpu)) {\n"
         "\t\t\tgmu_write(gmu, 0x50f1, 1);\n"
         "\t\t\tdev_err(gmu->dev, \"K7GPU: r133 fal=%08x falnext=%08x\\n\",\n"
         "\t\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_CX_GMU_CX_FAL_INTF), gmu_read(gmu, 0x50f1));\n"
         "\t\t}\n\t}\n")

    edit(root, gmu,
         "\tchipid = adreno_gpu->rev.core << 24;\n",
         "\tgmu_write(gmu, REG_A6XX_GMU_CM3_CFG, 0x4052);\n"
         "\tchipid = adreno_gpu->rev.core << 24;\n")

    edit(root, gmu,
         "\tgmu_write(gmu, REG_A6XX_GMU_HFI_SFR_ADDR, chipid);\n",
         "\tgmu_write(gmu, REG_A6XX_GMU_HFI_SFR_ADDR, chipid);\n"
         "\tif (adreno_is_a620(adreno_gpu))\n"
         "\t\tdev_err(gmu->dev, \"K7GPU: r133 chipid=%08x sfr=%08x\\n\",\n"
         "\t\t\tchipid, gmu_read(gmu, REG_A6XX_GMU_HFI_SFR_ADDR));\n")

    edit(root, gpu,
         "\tif ((!state && !val) || (state && (val == clock_cntl_on)))\n\t\treturn;\n",
         "\tdev_err(&gpu->pdev->dev, \"K7GPU: r133 hwcg state=%d val=%08x want=%08x ops=%d\\n\",\n"
         "\t\tstate, val, clock_cntl_on, k7gpu_ops);\n"
         "\tif (!(adreno_is_a620(adreno_gpu) && (k7gpu_ops & 128)) &&\n"
         "\t    ((!state && !val) || (state && (val == clock_cntl_on))))\n"
         "\t\treturn;\n")

def k7_r134_gpufix(root):
    # K7 r134: align vendor order - OOB GPU_SET first, then H2F_MSG_START.
    hfi = "drivers/gpu/drm/msm/adreno/a6xx_hfi.c"
    gpu = "drivers/gpu/drm/msm/adreno/a6xx_gpu.c"
    hdr = "drivers/gpu/drm/msm/adreno/a6xx_gmu.h"

    edit(root, hfi,
         "static int a6xx_hfi_send_start(struct a6xx_gmu *gmu)\n",
         "int a6xx_hfi_send_start(struct a6xx_gmu *gmu)\n")

    edit(root, hfi,
         "\t/*\n"
         "\t * Downstream driver sends this in its \"a6xx_hw_init\" equivalent,\n"
         "\t * but seems to be no harm in sending it here\n"
         "\t */\n"
         "\tret = a6xx_hfi_send_start(gmu);\n"
         "\tif (ret)\n"
         "\t\treturn ret;\n",
         "\t/* K7 r134: defer H2F_MSG_START to a6xx_hw_init after GPU_SET OOB */\n")

    edit(root, hdr,
         "int a6xx_hfi_start(struct a6xx_gmu *gmu, int boot_state);\n",
         "int a6xx_hfi_start(struct a6xx_gmu *gmu, int boot_state);\n"
         "int a6xx_hfi_send_start(struct a6xx_gmu *gmu);\n")

    edit(root, gpu,
         "\t\tk7_r131_gxfix(gpu, a6xx_gpu);\n",
         "\t\tk7_r131_gxfix(gpu, a6xx_gpu);\n"
         "\t\t{\n"
         "\t\t\tint k7r134_ret;\n"
         "\t\t\tu32 k7r134_gx;\n"
         "\t\t\tk7r134_gx = gmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS);\n"
         "\t\t\tdev_err(&gpu->pdev->dev, \"K7GPU: r134 post_oob gx=%08x\\n\", k7r134_gx);\n"
         "\t\t\tk7r134_ret = a6xx_hfi_send_start(&a6xx_gpu->gmu);\n"
         "\t\t\tk7r134_gx = gmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS);\n"
         "\t\t\tdev_err(&gpu->pdev->dev, \"K7GPU: r134 post_start ret=%d gx=%08x\\n\", k7r134_ret, k7r134_gx);\n"
         "\t\t}\n")


def k7_r135_gpufix(root):
    # K7 r135: enable PDC 4th TCS command slot (vrm.soc) via CMD_ENABLE_BANK bit3.
    gmu = "drivers/gpu/drm/msm/adreno/a6xx_gmu.c"
    cond = "(vrm_resource_addr && adreno_is_a620(adreno_gpu)) ? 0xf : 7"

    edit(root, gmu,
         "\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD_ENABLE_BANK, 7);\n",
         "\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD_ENABLE_BANK, " + cond + ");\n")

    edit(root, gmu,
         "\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD_ENABLE_BANK, 7);\n"
         "\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD_WAIT_FOR_CMPL_BANK, 0);\n",
         "\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD_ENABLE_BANK, " + cond + ");\n"
         "\tpdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD_WAIT_FOR_CMPL_BANK, 0);\n"
         "\tif (adreno_is_a620(adreno_gpu))\n"
         "\t\tdev_err(gmu->dev, \"K7GPU: r135 pdc bank t1=%08x t3=%08x vrm=%x\\n\",\n"
         "\t\t\treadl(pdcptr + (REG_A6XX_PDC_GPU_TCS1_CMD_ENABLE_BANK << 2)),\n"
         "\t\t\treadl(pdcptr + (REG_A6XX_PDC_GPU_TCS3_CMD_ENABLE_BANK << 2)),\n"
         "\t\t\tvrm_resource_addr);\n")


def k7_r136_gpufix(root):
    """K7 r136: vendor K7 GPU chipid 0x06020000 + pre-start GBIF halt clear + GMU log/pll dump."""
    gmu = "drivers/gpu/drm/msm/adreno/a6xx_gmu.c"
    gpu = "drivers/gpu/drm/msm/adreno/a6xx_gpu.c"

    # 1) Vendor lito-gpu.dtsi declares qcom,chipid=<0x06020000> (620.0), while our
    # old DTB said qcom,adreno-620.1 -> chipid 0x06020200/0x06020100. Use vendor value.
    edit(root, gmu,
         "\tchipid |= adreno_gpu->rev.patchid << 8;\n",
         "\tchipid |= adreno_gpu->rev.patchid << 8;\n"
         "\tif (adreno_is_a620(adreno_gpu))\n"
         "\t\tchipid = 0x06020000;\n")

    # 2) Vendor a6xx_gmu_start clears GBIF_HALT before releasing CM3 reset.
    edit(root, gmu,
         "\t/* Set up the lowest idle level on the GMU */\n"
         "\ta6xx_gmu_power_config(gmu);\n\n"
         "\tret = a6xx_gmu_start(gmu);\n"
         "\tif (ret)\n"
         "\t\treturn ret;\n",
         "\t/* Set up the lowest idle level on the GMU */\n"
         "\ta6xx_gmu_power_config(gmu);\n\n"
         "\tif (adreno_is_a620(adreno_gpu)) {\n"
         "\t\tstruct msm_gpu *k7gpu = &a6xx_gpu->base.base;\n"
         "\t\tgpu_write(k7gpu, REG_A6XX_GBIF_HALT, 0);\n"
         "\t\tdev_err(gmu->dev, \"K7GPU: r136 pre_start gbif=%08x chipid=%08x\\n\",\n"
         "\t\t\tgpu_read(k7gpu, REG_A6XX_GBIF_HALT), chipid);\n"
         "\t}\n\n"
         "\tret = a6xx_gmu_start(gmu);\n"
         "\tif (ret)\n"
         "\t\treturn ret;\n"
         "\tif (adreno_is_a620(adreno_gpu))\n"
         "\t\tdev_err(gmu->dev, \"K7GPU: r136 post_start dtcm=%08x cm3cfg=%08x rpmh=%08x gxv=%08x mxv=%08x sfr=%08x\\n\",\n"
         "\t\t\tgmu_read(gmu, REG_A6XX_GMU_CM3_DTCM_START + (0x3fdc >> 2)),\n"
         "\t\t\tgmu_read(gmu, REG_A6XX_GMU_CM3_CFG),\n"
         "\t\t\tgmu_read(gmu, 0x50ec), gmu_read(gmu, 0x23f9), gmu_read(gmu, 0x23fa),\n"
         "\t\t\tgmu_read(gmu, REG_A6XX_GMU_HFI_SFR_ADDR));\n")

    # 3) GMU log + GPUCC PLL0 dump helper (top-level, before k7_cp_fail_dump).
    anchor = "static void k7_cp_fail_dump(struct msm_gpu *gpu, struct msm_ringbuffer *ring)\n{\n"
    helper = """static void k7_r136_dump(struct device *dev, struct a6xx_gmu *gmu)
{
\tvoid __iomem *cc;

\tif (gmu && gmu->log.virt) {
\t\tu32 *p = gmu->log.virt;
\t\tdev_err(dev, "K7GPU: r136 gmulog iova=%llx first=%08x %08x %08x %08x %08x %08x %08x %08x\\n",
\t\t\t(unsigned long long)gmu->log.iova, p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7]);
\t\tprint_hex_dump(KERN_ERR, "K7GMULOG: ", DUMP_PREFIX_OFFSET, 16, 1, p, 1024, false);
\t}
\tcc = ioremap(0x3d90000, 0x9000);
\tif (cc) {
\t\tdev_err(dev, "K7GPU: r136 pll0 mode=%08x l=%08x a=%08x u=%08x cfg=%08x st=%08x | pll1 mode=%08x l=%08x st=%08x\\n",
\t\t\treadl(cc + 0x0), readl(cc + 0x4), readl(cc + 0x8), readl(cc + 0x10),
\t\t\treadl(cc + 0x14), readl(cc + 0x24),
\t\t\treadl(cc + 0x100), readl(cc + 0x104), readl(cc + 0x124));
\t\tiounmap(cc);
\t}
}

"""
    edit(root, gpu, anchor, helper + anchor)
    edit(root, gpu,
         "\tk7_cc_dump(&gpu->pdev->dev, \"fail\");\n"
         "\tk7_pdc_dump(&gpu->pdev->dev, \"fail\");\n",
         "\tk7_cc_dump(&gpu->pdev->dev, \"fail\");\n"
         "\tk7_pdc_dump(&gpu->pdev->dev, \"fail\");\n"
         "\tk7_r136_dump(&gpu->pdev->dev, gmu);\n")


def k7_r137_gpufix(root):
    """K7 r137: clean vendor-order GX bring-up: CM3_CFG=0x4052, remove r130/r131
    register pokes, clear GBIF+RBBM GBIF halt after OOB, v2 chipid 0x06020100."""
    gmu = "drivers/gpu/drm/msm/adreno/a6xx_gmu.c"
    gpu = "drivers/gpu/drm/msm/adreno/a6xx_gpu.c"

    # 0) v2 silicon (lito-v2.dtsi qcom,chipid=0x06020001) -> vendor GMU SFR 0x06020100.
    edit(root, gmu,
         "\tif (adreno_is_a620(adreno_gpu))\n"
         "\t\tchipid = 0x06020000;\n",
         "\tif (adreno_is_a620(adreno_gpu))\n"
         "\t\tchipid = 0x06020100;\n")

    # 1) Vendor + latest mainline write CM3_CFG=0x4052 before starting CM3
    #    (avoid booting straight into NMI handler after snapshots).
    edit(root, gmu,
         "\tgmu_write(gmu, REG_A6XX_GMU_AHB_FENCE_RANGE_0,\n"
         "\t\t(1 << 31) | (0xa << 18) | (0xa0));\n\n"
         "\tchipid = adreno_gpu->rev.core << 24;\n",
         "\tgmu_write(gmu, REG_A6XX_GMU_AHB_FENCE_RANGE_0,\n"
         "\t\t(1 << 31) | (0xa << 18) | (0xa0));\n\n"
         "\tgmu_write(gmu, REG_A6XX_GMU_CM3_CFG, 0x4052);\n"
         "\tdev_err(gmu->dev, \"K7GPU: r137 cm3cfg_set=%08x\\n\",\n"
         "\t\tgmu_read(gmu, REG_A6XX_GMU_CM3_CFG));\n\n"
         "\tchipid = adreno_gpu->rev.core << 24;\n")

    # 2) Keep GX clocks untouched: r130 raw clock pokes disabled.
    edit(root, gpu,
         "\twritel(1, cc + 0x1064);\n"
         "\tif (vsense)\n"
         "\t\twritel(1, cc + 0x1058);\n"
         "\tudelay(50);\n",
         "\t/* K7 r137: GX clocks left to GMU firmware, no raw pokes */\n"
         "\t(void)vsense;\n"
         "\tudelay(50);\n")

    # 3) Disable r131 destructive reset/clock pokes + OOB redo; only log state.
    edit(root, gpu,
         "\t\tk7_r131_gxfix(gpu, a6xx_gpu);\n",
         "\t\t/* K7 r137: r131 reset/clock pokes disabled */\n"
         "\t\tdev_err(&gpu->pdev->dev, \"K7GPU: r137 pre_gbif gx=%08x gbif=%08x rb=%08x\\n\",\n"
         "\t\t\tgmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS),\n"
         "\t\t\tgpu_read(gpu, REG_A6XX_GBIF_HALT), gpu_read(gpu, 0x16));\n")

    # 4) Latest mainline hw_init: clear both GBIF_HALT and RBBM_GBIF_HALT after OOB.
    edit(root, gpu,
         "\t\t\tdev_err(&gpu->pdev->dev, \"K7GPU: r134 post_start ret=%d gx=%08x\\n\", k7r134_ret, k7r134_gx);\n"
         "\t\t}\n"
         "\tgpu_write(gpu, REG_A6XX_RBBM_SECVID_TSB_CNTL, 0);\n",
         "\t\t\tdev_err(&gpu->pdev->dev, \"K7GPU: r134 post_start ret=%d gx=%08x\\n\", k7r134_ret, k7r134_gx);\n"
         "\t\t}\n"
         "\t{\n"
         "\t\tu32 k7g1 = gpu_read(gpu, REG_A6XX_GBIF_HALT);\n"
         "\t\tu32 k7a1 = gpu_read(gpu, REG_A6XX_GBIF_HALT_ACK);\n"
         "\t\tu32 k7r1 = gpu_read(gpu, 0x16);\n"
         "\t\tu32 k7ra = gpu_read(gpu, 0x17);\n"
         "\t\tdev_err(&gpu->pdev->dev, \"K7GPU: r137 pre_clear gbif=%08x ack=%08x rb=%08x rback=%08x\\n\",\n"
         "\t\t\tk7g1, k7a1, k7r1, k7ra);\n"
         "\t\tgpu_write(gpu, REG_A6XX_GBIF_HALT, 0);\n"
         "\t\tgpu_read(gpu, REG_A6XX_GBIF_HALT);\n"
         "\t\tgpu_write(gpu, 0x16, 0);\n"
         "\t\tgpu_read(gpu, 0x16);\n"
         "\t\tdev_err(&gpu->pdev->dev, \"K7GPU: r137 post_clear gbif=%08x rb=%08x gx=%08x\\n\",\n"
         "\t\t\tgpu_read(gpu, REG_A6XX_GBIF_HALT), gpu_read(gpu, 0x16),\n"
         "\t\t\tgmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS));\n"
         "\t}\n"
         "\tgpu_write(gpu, REG_A6XX_RBBM_SECVID_TSB_CNTL, 0);\n")

if __name__ == "__main__":
    main()
