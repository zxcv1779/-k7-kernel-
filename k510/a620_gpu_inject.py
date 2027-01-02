#!/usr/bin/env python3
"""r130: revert r129 pre-HFI OOB; enable gx_gmu_clk before OOB GPU_SET in hw_init."""
import os

NEW_FUNC = r'''def k7_r130_gpufix(root):
    """K7 r130: restore OOB in hw_init and vote gx_gmu_clk/vsense on around it."""
    gpu = "drivers/gpu/drm/msm/adreno/a6xx_gpu.c"
    edit(root, gpu,
         "#include <linux/io.h>\n",
         "#include <linux/io.h>\n#include <linux/delay.h>\n")

    anchor = "static void k7_cc_dump(struct device *dev, const char *tag)\n"
    helper = r''' + "'''" + r'''static void k7_r130_gxclk(struct device *dev, const char *tag, bool vsense)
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

''' + "'''" + r'''
    edit(root, gpu, anchor, helper + anchor)

    old2 = r''' + "'''" + r'''		k7_cc_dump(&gpu->pdev->dev, "pre");
		k7oob = a6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);
		dev_err(&gpu->pdev->dev, "K7GPU: r128 oob_gpu ret=%d gx=%08x rpmh=%08x intr=%08x\n",''' + "'''" + r'''
    new2 = r''' + "'''" + r'''		k7_cc_dump(&gpu->pdev->dev, "pre");
		k7_r130_gxclk(&gpu->pdev->dev, "before_oob", true);
		k7oob = a6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);
		dev_err(&gpu->pdev->dev, "K7GPU: r130 oob_gpu ret=%d gx=%08x rpmh=%08x intr=%08x\n",''' + "'''" + r'''
    edit(root, gpu, old2, new2)

    old3 = r''' + "'''" + r'''			gmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO));
		k7_cc_dump(&gpu->pdev->dev, "post");
		k7_pdc_dump(&gpu->pdev->dev, "post");''' + "'''" + r'''
    new3 = r''' + "'''" + r'''			gmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO));
		k7_r130_gxclk(&gpu->pdev->dev, "after_oob", true);
		dev_err(&gpu->pdev->dev, "K7GPU: r130 after_oob gx=%08x\n",
			gmu_read(&a6xx_gpu->gmu, REG_A6XX_GMU_SPTPRAC_PWR_CLK_STATUS));
		k7_cc_dump(&gpu->pdev->dev, "post");
		k7_pdc_dump(&gpu->pdev->dev, "post");''' + "'''" + r'''
    edit(root, gpu, old3, new3)
'''

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8", errors="surrogateescape").read()

# r130 supersedes r129: never invoke r129 even if a previous build's
# publish step committed its call into k510/apply.py.
s = s.replace("    k7_r129_gpufix(root)\n", "")
call_anchor = "    k7_r128_gpufix(root)\n"
assert s.count(call_anchor) == 1, "r128 call anchor missing"

if "def k7_r130_gpufix(root):" not in s:
    end_anchor = 'if __name__ == "__main__":\n'
    assert s.count(end_anchor) == 1, "end anchor missing"
    s = s.replace(end_anchor, NEW_FUNC + "\n" + end_anchor, 1)
    print("a620_gpu_inject r130 function injected")

# Ensure exactly one r130 call, immediately after r128.
s = s.replace("    k7_r130_gpufix(root)\n", "")
s = s.replace(call_anchor, call_anchor + "    k7_r130_gpufix(root)\n", 1)
print("a620_gpu_inject r130 call order fixed")

open(p, "w", encoding="utf-8", errors="surrogateescape").write(s)
