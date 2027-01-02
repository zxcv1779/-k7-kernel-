#!/usr/bin/env python3
"""A620 GPU bring-up r123: fix GX power-up (PDC VRM), HWCG WFI, PC ECO, SMMU.

Based on r122 bitmask ops (boot param msm.k7gpu_ops=N, default 0):

  bit0 (1): clear GBIF_HALT / RBBM_GBIF_HALT (posted writes)
  bit1 (2): A620 GMU AO CGC writes + GMU_CX_GMU_WFI_CONFIG=2 in a6xx_set_hwcg
  bit2 (4): A620 PC_DBG_ECO_CNTL = 0x00010200 (prim_fifo | disable_tseskip)
  bit3 (8): GMU-only register dump on CP init timeout

Unconditional (new in r123):
  - a6xx_gmu.c: A620 PDC TCS1/TCS3 4th command on cmd_db "vrm.soc"
    (vendor 4.19 a6xx_load_pdc_ucode only does this for A620; without
     it the GPU GX rail VRM is never enabled by the PDC power-up seq).
  - sm7250.dtsi: add GPU_CC_HLOS1_VOTE_GPU_SMMU_CLK to gpu_smmu clocks.
  - arm-smmu.c: keep qcom,sm7250-smmu-500 runtime-active (no autosuspend).
"""
import os

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8").read()
if "A620 GPU bring-up (r123)" in s:
    print("a620_gpu_inject r123 already applied")
    raise SystemExit(0)

# Drop the r117 cmd-db PDC block if present.
start = s.find("    # ------------------------------------------------------ Adreno 620 PDC (GMU)")
end = s.find("    # ------------------------------------------------------------------ display", start)
if start != -1 and end != -1:
    s = s[:start] + s[end:]
    print("removed r117 PDC cmd-db block")

# Drop any earlier A620 GPU block written back by CI.
for tag in ("A620 GPU bring-up (r118)", "A620 GPU bring-up (r119)",
            "A620 GPU bring-up (r120)", "A620 GPU bring-up (r121)",
            "A620 GPU bring-up (r122)"):
    i = s.find("    # -------------------------------------------------- " + tag)
    if i != -1:
        j = s.find("    # ------------------------------------------------------------------ display", i)
        if j != -1:
            s = s[:i] + s[j:]
            print("removed old block:", tag)

anchor = "    # ------------------------------------------------------------------ display\n"
assert anchor in s, "display anchor missing"
block = r'''    # -------------------------------------------------- A620 GPU bring-up (r123)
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
         "#define REG_A6XX_GMU_CX_GMU_WFI_CONFIG\t\t\t\t0x0001f802\n")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """#include <linux/devfreq.h>

#define GPU_PAS_ID 13
""",
         """#include <linux/devfreq.h>
#include <linux/moduleparam.h>

#define GPU_PAS_ID 13

static int k7gpu_ops;
module_param(k7gpu_ops, int, 0644);
MODULE_PARM_DESC(k7gpu_ops, "K7 GPU r123 optional ops bitmask (0=r116 path)");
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
         """\tdev_err(&gpu->pdev->dev, "K7GPU: r123 hw_init ops=%d\\n", k7gpu_ops);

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

    # a6xx_cp_init(): optional GMU-only dump on timeout (bit3), always -EINVAL
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\ta6xx_flush(gpu, ring);
\treturn a6xx_idle(gpu, ring) ? 0 : -EINVAL;
}""",
         """\ta6xx_flush(gpu, ring);
\tif (a6xx_idle(gpu, ring))
\t\treturn 0;

\tif (k7gpu_ops & 8) {
\t\tstruct a6xx_gmu *gmu = &to_a6xx_gpu(to_adreno_gpu(gpu))->gmu;

\t\tdev_err(&gpu->pdev->dev, "K7GPU: cp_init fail (GMU-only dump)\\n");
\t\tdev_err(&gpu->pdev->dev,
\t\t\t"K7GPU: gmu pwr=%08x intr=%08x ao=%08x cgc=%08x/%08x/%08x wfi=%08x\\n",
\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_CX_GMU_RPMH_POWER_STATE),
\t\t\tgmu_read(gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO),
\t\t\tgmu_read(gmu, REG_A6XX_GMU_AO_HOST_INTERRUPT_STATUS),
\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_MODE_CNTL),
\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_DELAY_CNTL),
\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_HYST_CNTL),
\t\t\tgmu_read(gmu, REG_A6XX_GMU_CX_GMU_WFI_CONFIG));
\t}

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

    # sm7250.dtsi: gpu_smmu also needs GPU_CC_HLOS1_VOTE_GPU_SMMU_CLK (like vendor)
    edit(root, "arch/arm64/boot/dts/qcom/sm7250.dtsi",
         """\t\t\tclocks = <&gpucc GPU_CC_AHB_CLK>,
\t\t\t\t <&gcc GCC_GPU_MEMNOC_GFX_CLK>,
\t\t\t\t <&gcc GCC_GPU_SNOC_DVM_GFX_CLK>;
\t\t\tclock-names = "ahb", "bus", "iface";
\t\t\tpower-domains = <&gpucc GPU_CX_GDSC>;
""",
         """\t\t\tclocks = <&gpucc GPU_CC_AHB_CLK>,
\t\t\t\t <&gcc GCC_GPU_MEMNOC_GFX_CLK>,
\t\t\t\t <&gcc GCC_GPU_SNOC_DVM_GFX_CLK>,
\t\t\t\t <&gpucc GPU_CC_HLOS1_VOTE_GPU_SMMU_CLK>;
\t\t\tclock-names = "ahb", "bus", "iface", "smmu_vote";
\t\t\tpower-domains = <&gpucc GPU_CX_GDSC>;
""")

    # arm-smmu.c: keep qcom,sm7250-smmu-500 runtime-active (no autosuspend)
    edit(root, "drivers/iommu/arm/arm-smmu/arm-smmu.c",
         """\tif (dev->pm_domain) {
\t\tpm_runtime_set_active(dev);
\t\tpm_runtime_enable(dev);
\t}
""",
         """\tif (dev->pm_domain) {
\t\tpm_runtime_set_active(dev);
\t\tif (of_device_is_compatible(dev->of_node, "qcom,sm7250-smmu-500")) {
\t\t\tdev_info(dev, "K7GPU: keeping gpu_smmu runtime-active\\n");
\t\t} else {
\t\t\tpm_runtime_enable(dev);
\t\t}
\t}
""")

'''
s = s.replace(anchor, block + anchor, 1)
open(p, "w", encoding="utf-8").write(s)
print("a620_gpu_inject r123 injected")
