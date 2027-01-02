#!/usr/bin/env python3
"""r129: vendor-order OOB GPU_SET before HFI START + GX boundary clock vote."""
import os

NEW_FUNC = r'''def k7_r129_gpufix(root):
    """K7 r129: vendor A620 order - OOB GPU_SET before HFI START, GX clocks on."""
    hfi = "drivers/gpu/drm/msm/adreno/a6xx_hfi.c"
    edit(root, hfi, "#include <linux/completion.h>\n",
         "#include <linux/completion.h>\n#include <linux/io.h>\n#include <linux/delay.h>\n")
    old = r''' + "'''" + r'''	ret = a6xx_hfi_send_core_fw_start(gmu);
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
}''' + "'''" + r'''
    new = r''' + "'''" + r'''	ret = a6xx_hfi_send_core_fw_start(gmu);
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
}''' + "'''" + r'''
    edit(root, hfi, old, new)

    gpu = "drivers/gpu/drm/msm/adreno/a6xx_gpu.c"
    old2 = r''' + "'''" + r'''		k7_cc_dump(&gpu->pdev->dev, "pre");
		k7oob = a6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);
		dev_err(&gpu->pdev->dev, "K7GPU: r128 oob_gpu ret=%d gx=%08x rpmh=%08x intr=%08x\n",''' + "'''" + r'''
    new2 = r''' + "'''" + r'''		k7_cc_dump(&gpu->pdev->dev, "pre");
		k7oob = 0; /* r129: OOB GPU_SET already raised before HFI START */
		dev_err(&gpu->pdev->dev, "K7GPU: r129 hw_init skip oob_gpu ret=%d gx=%08x rpmh=%08x intr=%08x\n",''' + "'''" + r'''
    edit(root, gpu, old2, new2)
'''

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8", errors="surrogateescape").read()

if "def k7_r129_gpufix(root):" not in s:
    call_anchor = "    k7_r128_gpufix(root)\n"
    assert s.count(call_anchor) == 1, "r128 call anchor missing"
    s = s.replace(call_anchor, call_anchor + "    k7_r129_gpufix(root)\n", 1)
    end_anchor = 'if __name__ == "__main__":\n'
    assert s.count(end_anchor) == 1, "end anchor missing"
    s = s.replace(end_anchor, NEW_FUNC + "\n" + end_anchor, 1)
    print("a620_gpu_inject r129 patches injected")
else:
    print("a620_gpu_inject r129 already present")

open(p, "w", encoding="utf-8", errors="surrogateescape").write(s)
