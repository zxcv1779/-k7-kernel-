import os

NEW_FUNC = r'''def k7_r133_gpufix(root):
    # K7 r133: align A620 GMU bring-up with mainline 7.3/vendor missing writes:
    # FALNEXT_INTF veto, CM3_CFG=0x4052, force GX SPTPRAC/GX clocks and hwcg run.
    gmu = "drivers/gpu/drm/msm/adreno/a6xx_gmu.c"
    gpu = "drivers/gpu/drm/msm/adreno/a6xx_gpu.c"

    old = r'''	if (adreno_is_a650(adreno_gpu))
		gmu_write(gmu, REG_A6XX_GPU_GMU_CX_GMU_CX_FAL_INTF, 1);
'''
    new = r'''	if (adreno_is_a650(adreno_gpu))
		gmu_write(gmu, REG_A6XX_GPU_GMU_CX_GMU_CX_FAL_INTF, 1);

	/* K7 r133: mainline 7.3 writes both FALNEXT and FAL for a650-family */
	if (adreno_is_a620(adreno_gpu)) {
		u32 fal_old = gmu_read(gmu, REG_A6XX_GPU_GMU_CX_GMU_CX_FAL_INTF);
		gmu_write(gmu, 0x50f1, 1);
		dev_err(gmu->dev, "K7GPU: r133 fal old=%08x next=%08x\n",
			fal_old, gmu_read(gmu, 0x50f1));
	}
'''
    edit(root, gmu, old, new)

    old = r'''	gmu_write(gmu, REG_A6XX_GMU_AHB_FENCE_RANGE_0,
		(1 << 31) | (0xa << 18) | (0xa0));

	chipid = adreno_gpu->rev.core << 24;
'''
    new = r'''	gmu_write(gmu, REG_A6XX_GMU_AHB_FENCE_RANGE_0,
		(1 << 31) | (0xa << 18) | (0xa0));

	/* K7 r133: vendor/7.3 program CM3_CFG before starting CM3 */
	if (adreno_is_a620(adreno_gpu)) {
		u32 cfg_old = gmu_read(gmu, REG_A6XX_GMU_CM3_CFG);
		gmu_write(gmu, REG_A6XX_GMU_CM3_CFG, 0x4052);
		dev_err(gmu->dev, "K7GPU: r133 cm3_cfg old=%08x new=%08x\n",
			cfg_old, gmu_read(gmu, REG_A6XX_GMU_CM3_CFG));
	}

	chipid = adreno_gpu->rev.core << 24;
'''
    edit(root, gmu, old, new)

    # Log chipid composition right after writing HFI_SFR_ADDR
    old = r'''	gmu_write(gmu, REG_A6XX_GMU_HFI_SFR_ADDR, chipid);
'''
    new = r'''	gmu_write(gmu, REG_A6XX_GMU_HFI_SFR_ADDR, chipid);
	if (adreno_is_a620(adreno_gpu))
		dev_err(gmu->dev, "K7GPU: r133 chipid=%08x rev=%d.%d.%d.%d sfr=%08x\n",
			chipid, adreno_gpu->rev.core, adreno_gpu->rev.major,
			adreno_gpu->rev.minor, adreno_gpu->rev.patchid,
			gmu_read(gmu, REG_A6XX_GMU_HFI_SFR_ADDR));
'''
    edit(root, gmu, old, new)

    # Force hwcg programming to really run on A620 when k7gpu_ops bit7 is set
    old = r'''	/* Don't re-program the registers if they are already correct */
	if ((!state && !val) || (state && (val == clock_cntl_on)))
		return;
'''
    new = r'''	/* Don't re-program the registers if they are already correct */
	if (adreno_is_a620(adreno_gpu))
		dev_err(&gpu->pdev->dev, "K7GPU: r133 hwcg state=%d val=%08x want=%08x ops=%d\n",
			state, val, clock_cntl_on, k7gpu_ops);
	if (!(adreno_is_a620(adreno_gpu) && (k7gpu_ops & 128)) &&
	    ((!state && !val) || (state && (val == clock_cntl_on))))
		return;
'''
    edit(root, gpu, old, new)

    # Pre-hwcg GX clock poke + diagnostics
    anchor = "static void k7_cc_dump(struct device *dev, const char *tag)\n"
    helper = r'''static void k7_r133_gxclk(struct device *dev, struct msm_gpu *gpu,
			  struct a6xx_gpu *a6xx_gpu)
{
	struct a6xx_gmu *gmu = &a6xx_gpu->gmu;
	void __iomem *cc = ioremap(0x3d90000, 0x9000);
	u32 gx_before = gmu_read(gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS);
	u32 sp_before = gmu_read(gmu, REG_A6XX_GPU_GMU_GX_SPTPRAC_CLOCK_CONTROL);
	u32 rb = gpu_read(gpu, REG_A6XX_RBBM_CLOCK_CNTL);
	u32 c0 = 0xffffffff, c1 = 0xffffffff, c2 = 0xffffffff;

	if (cc) {
		c0 = readl(cc + 0x1064);
		c1 = readl(cc + 0x1058);
		c2 = readl(cc + 0x100c);
		writel(c0 | 1, cc + 0x1064);
		writel(c1 | 1, cc + 0x1058);
		udelay(50);
		dev_err(dev, "K7GPU: r133 gxclk %08x->%08x vs %08x->%08x gxgdscr=%08x\n",
			c0, readl(cc + 0x1064), c1, readl(cc + 0x1058), c2);
		iounmap(cc);
	}
	gmu_rmw(gmu, REG_A6XX_GPU_GMU_GX_SPTPRAC_CLOCK_CONTROL, 0, 1);
	udelay(50);
	dev_err(dev, "K7GPU: r133 pre_hwcg gx=%08x sp=%08x->%08x rb=%08x\n",
		gx_before, sp_before,
		gmu_read(gmu, REG_A6XX_GPU_GMU_GX_SPTPRAC_CLOCK_CONTROL), rb);
}

'''
    edit(root, gpu, anchor, helper + anchor)

    old = r'''	a6xx_set_hwcg(gpu, true);
'''
    new = r'''	if (adreno_is_a620(adreno_gpu))
		k7_r133_gxclk(&gpu->pdev->dev, gpu, a6xx_gpu);
	a6xx_set_hwcg(gpu, true);
'''
    edit(root, gpu, old, new)
'''

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8", errors="surrogateescape").read()

call_anchor = "    k7_r132_gpufix(root)\n"
assert s.count(call_anchor) == 1, "r132 call anchor missing: %d" % s.count(call_anchor)

if "def k7_r133_gpufix(root):" not in s:
    end_anchor = 'if __name__ == "__main__":\n'
    assert s.count(end_anchor) == 1, "end anchor missing"
    s = s.replace(end_anchor, NEW_FUNC + "\n" + end_anchor, 1)
    print("a620_gpu_inject r133 function injected")

s = s.replace("    k7_r133_gpufix(root)\n", "")
s = s.replace(call_anchor, call_anchor + "    k7_r133_gpufix(root)\n", 1)
print("a620_gpu_inject r133 call order fixed")

open(p, "w", encoding="utf-8", errors="surrogateescape").write(s)
