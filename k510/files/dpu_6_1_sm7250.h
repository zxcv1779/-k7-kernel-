/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * SM7250 (Lito) DPU 6.1 catalog for Linux 5.10.
 *
 * Derived from sm7250-mainline's dpu_6_1_sm7250.h and mapped onto the
 * 5.10 DPU catalog structures (no DSC / merge-3D / WB in 5.10).
 * Register offsets are relative to the mdp_mmio base (0xae01000).
 * Blocks: 4 CTL, 2 VIG + 3 DMA, 4 LM, 4 PP, 4 INTF (DP/DSI/DSI/DP),
 * 1 VBIF, 1 REG_DMA.  UBWC 3.0, qseed3 lite (treated as qseed3),
 * smart-dma v2.5 (treated as v2).
 *
 * This header is included from dpu_hw_catalog.c after the shared
 * sdm845/sc7180 sub-block tables it refers to.
 */

static const struct dpu_caps sm7250_dpu_caps = {
	.max_mixer_width = 2560,
	.max_mixer_blendstages = 0x9,
	.qseed_type = DPU_SSPP_SCALER_QSEED3,
	.smart_dma_rev = DPU_SSPP_SMART_DMA_V2,
	.ubwc_version = DPU_HW_UBWC_VER_30,
	.has_src_split = true,
	.has_dim_layer = true,
	.has_idle_pc = true,
	/* 5.10 has no merge-3d block support; not needed for a single LM */
	.has_3d_merge = false,
	.max_linewidth = 2880,
	.pixel_ram_size = DEFAULT_PIXEL_RAM_SIZE,
};

static const struct dpu_mdp_cfg sm7250_mdp[] = {
	{
		.name = "top_0", .id = MDP_TOP,
		.base = 0x0, .len = 0x494,
		.features = 0,
		.highest_bank_bit = 0x3,
		.clk_ctrls[DPU_CLK_CTRL_VIG0] = {
			.reg_off = 0x2ac, .bit_off = 0 },
		.clk_ctrls[DPU_CLK_CTRL_VIG1] = {
			.reg_off = 0x2b4, .bit_off = 0 },
		.clk_ctrls[DPU_CLK_CTRL_DMA0] = {
			.reg_off = 0x2ac, .bit_off = 8 },
		.clk_ctrls[DPU_CLK_CTRL_DMA1] = {
			.reg_off = 0x2b4, .bit_off = 8 },
		.clk_ctrls[DPU_CLK_CTRL_CURSOR0] = {
			.reg_off = 0x2c4, .bit_off = 8 },
		.clk_ctrls[DPU_CLK_CTRL_REG_DMA] = {
			.reg_off = 0x2bc, .bit_off = 20 },
	},
};

static const struct dpu_ctl_cfg sm7250_ctl[] = {
	{
		.name = "ctl_0", .id = CTL_0,
		.base = 0x1000, .len = 0x1dc,
		.features = BIT(DPU_CTL_ACTIVE_CFG) | BIT(DPU_CTL_SPLIT_DISPLAY),
	}, {
		.name = "ctl_1", .id = CTL_1,
		.base = 0x1200, .len = 0x1dc,
		.features = BIT(DPU_CTL_ACTIVE_CFG) | BIT(DPU_CTL_SPLIT_DISPLAY),
	}, {
		.name = "ctl_2", .id = CTL_2,
		.base = 0x1400, .len = 0x1dc,
		.features = BIT(DPU_CTL_ACTIVE_CFG),
	}, {
		.name = "ctl_3", .id = CTL_3,
		.base = 0x1600, .len = 0x1dc,
		.features = BIT(DPU_CTL_ACTIVE_CFG),
	},
};

#define SM7250_SSPP_BLK(_name, _id, _base, _fmask, _sblk, _xinid, _type, _clkctrl) \
	{ \
		.name = _name, .id = _id, \
		.base = _base, .len = 0x1f8, \
		.features = _fmask, \
		.sblk = _sblk, \
		.xin_id = _xinid, \
		.type = _type, \
		.clk_ctrl = _clkctrl \
	}

/* SM7250 SSPPs use SmartDMA v2 (fork: *_MASK_SDMA masks) */
#define SM7250_VIG_MASK		(VIG_SDM845_MASK | BIT(DPU_SSPP_SMART_DMA_V2))
#define SM7250_DMA_MASK		(DMA_SDM845_MASK | BIT(DPU_SSPP_SMART_DMA_V2))
#define SM7250_DMA_CURSOR_MASK	(DMA_CURSOR_SDM845_MASK | BIT(DPU_SSPP_SMART_DMA_V2))

static const struct dpu_sspp_cfg sm7250_sspp[] = {
	SM7250_SSPP_BLK("sspp_0", SSPP_VIG0, 0x4000, SM7250_VIG_MASK,
			&sdm845_vig_sblk_0, 0, SSPP_TYPE_VIG, DPU_CLK_CTRL_VIG0),
	SM7250_SSPP_BLK("sspp_1", SSPP_VIG1, 0x6000, SM7250_VIG_MASK,
			&sdm845_vig_sblk_1, 4, SSPP_TYPE_VIG, DPU_CLK_CTRL_VIG1),
	SM7250_SSPP_BLK("sspp_8", SSPP_DMA0, 0x24000, SM7250_DMA_MASK,
			&sdm845_dma_sblk_0, 1, SSPP_TYPE_DMA, DPU_CLK_CTRL_DMA0),
	SM7250_SSPP_BLK("sspp_9", SSPP_DMA1, 0x26000, SM7250_DMA_MASK,
			&sdm845_dma_sblk_1, 5, SSPP_TYPE_DMA, DPU_CLK_CTRL_DMA1),
	SM7250_SSPP_BLK("sspp_10", SSPP_DMA2, 0x28000, SM7250_DMA_CURSOR_MASK,
			&sdm845_dma_sblk_2, 9, SSPP_TYPE_DMA, DPU_CLK_CTRL_CURSOR0),
};

static const struct dpu_lm_cfg sm7250_lm[] = {
	LM_BLK("lm_0", LM_0, 0x44000, MIXER_SDM845_MASK,
		&sdm845_lm_sblk, PINGPONG_0, LM_1, 0),
	LM_BLK("lm_1", LM_1, 0x45000, MIXER_SDM845_MASK,
		&sdm845_lm_sblk, PINGPONG_1, LM_0, 0),
	LM_BLK("lm_2", LM_2, 0x46000, MIXER_SDM845_MASK,
		&sdm845_lm_sblk, PINGPONG_2, LM_3, 0),
	LM_BLK("lm_3", LM_3, 0x47000, MIXER_SDM845_MASK,
		&sdm845_lm_sblk, PINGPONG_3, LM_2, 0),
};

static const struct dpu_pingpong_cfg sm7250_pp[] = {
	PP_BLK("pingpong_0", PINGPONG_0, 0x70000),
	PP_BLK("pingpong_1", PINGPONG_1, 0x70800),
	PP_BLK("pingpong_2", PINGPONG_2, 0x71000),
	PP_BLK("pingpong_3", PINGPONG_3, 0x71800),
};

#define SM7250_INTF_BLK(_name, _id, _base, _type, _ctrl_id) \
	{ \
		.name = _name, .id = _id, \
		.base = _base, .len = 0x2b8, \
		.features = INTF_SC7180_MASK, \
		.type = _type, \
		.controller_id = _ctrl_id, \
		.prog_fetch_lines_worst_case = 24 \
	}

static const struct dpu_intf_cfg sm7250_intf[] = {
	SM7250_INTF_BLK("intf_0", INTF_0, 0x6a000, INTF_DP, 0),
	SM7250_INTF_BLK("intf_1", INTF_1, 0x6a800, INTF_DSI, 0),
	SM7250_INTF_BLK("intf_2", INTF_2, 0x6b000, INTF_DSI, 1),
	SM7250_INTF_BLK("intf_3", INTF_3, 0x6b800, INTF_DP, 1),
};

static const struct dpu_perf_cfg sm7250_perf_data = {
	.max_bw_low = 5760000,
	.max_bw_high = 8600000,
	.min_core_ib = 300000,
	.min_llcc_ib = 0,
	.min_dram_ib = 800000,
	.min_prefill_lines = 35,
	.danger_lut_tbl = {0xff, 0xffff, 0x0},
	.safe_lut_tbl = {0xfffc, 0xff00, 0xffff},
	.qos_lut_tbl = {
		{ .nentry = ARRAY_SIZE(sc7180_qos_linear),
		  .entries = sc7180_qos_linear },
		{ .nentry = ARRAY_SIZE(sc7180_qos_macrotile),
		  .entries = sc7180_qos_macrotile },
		{ .nentry = ARRAY_SIZE(sc7180_qos_nrt),
		  .entries = sc7180_qos_nrt },
	},
	.cdp_cfg = {
		{ .rd_enable = 1, .wr_enable = 1 },
		{ .rd_enable = 1, .wr_enable = 0 },
	},
	.clk_inefficiency_factor = 105,
	.bw_inefficiency_factor = 120,
};

static void sm7250_cfg_init(struct dpu_mdss_cfg *dpu_cfg)
{
	*dpu_cfg = (struct dpu_mdss_cfg){
		.caps = &sm7250_dpu_caps,
		.mdp_count = ARRAY_SIZE(sm7250_mdp),
		.mdp = sm7250_mdp,
		.ctl_count = ARRAY_SIZE(sm7250_ctl),
		.ctl = sm7250_ctl,
		.sspp_count = ARRAY_SIZE(sm7250_sspp),
		.sspp = sm7250_sspp,
		.mixer_count = ARRAY_SIZE(sm7250_lm),
		.mixer = sm7250_lm,
		.pingpong_count = ARRAY_SIZE(sm7250_pp),
		.pingpong = sm7250_pp,
		.intf_count = ARRAY_SIZE(sm7250_intf),
		.intf = sm7250_intf,
		.vbif_count = ARRAY_SIZE(sdm845_vbif),
		.vbif = sdm845_vbif,
		.reg_dma_count = 1,
		.dma_cfg = sm8250_regdma,
		.perf = sm7250_perf_data,
		.mdss_irqs = 0x3ff,
	};
}