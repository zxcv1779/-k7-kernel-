import os

NEW_FUNC = r"""def k7_r131_gpufix(root):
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
"""

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8", errors="surrogateescape").read()

call_anchor = "    k7_r130_gpufix(root)\n"
assert s.count(call_anchor) == 1, "r130 call anchor missing"

if "def k7_r131_gpufix(root):" not in s:
    end_anchor = 'if __name__ == "__main__":\n'
    assert s.count(end_anchor) == 1, "end anchor missing"
    s = s.replace(end_anchor, NEW_FUNC + "\n" + end_anchor, 1)
    print("a620_gpu_inject r131 function injected")

s = s.replace("    k7_r131_gpufix(root)\n", "")
s = s.replace(call_anchor, call_anchor + "    k7_r131_gpufix(root)\n", 1)
print("a620_gpu_inject r131 call order fixed")

open(p, "w", encoding="utf-8", errors="surrogateescape").write(s)
