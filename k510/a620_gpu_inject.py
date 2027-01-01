#!/usr/bin/env python3
"""A620 GPU bring-up r120.

r119 still booted to a black screen and produced no dmesg-ramoops panic
record; its only changes before a6xx_hw_init were in a6xx_gmu.c (FALNEXT,
CM3_CFG, hfi_start log).  r120 leaves a6xx_gmu.c completely untouched so
everything before a6xx_hw_init is identical to the working r116.

Inside a6xx_hw_init:
  * schedule a 3 s watchdog panic at the very start (covers OOB, GBIF,
    hwcg, PC_DBG and CP init); panic writes the full dmesg to pstore
    dmesg-ramoops-0, which TWRP leaves alone
  * print stage markers (printk only)
  * clear GBIF_HALT / RBBM_GBIF_HALT with posted writes only (no readback)
  * A620 PC_DBG_ECO_CNTL = 0x00010000 (prim_fifo_threshold)
  * A620 GMU AO CGC writes in a6xx_set_hwcg (GMU writes only)
  * on CP timeout dump GMU registers only (no GPU core register reads)
  * cancel watchdog on every hw_init exit
"""
import os

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8").read()
if "A620 GPU bring-up (r120)" in s:
    print("a620_gpu_inject r120 already applied")
    raise SystemExit(0)

# Drop the r117 cmd-db PDC block if present.
start = s.find("    # ------------------------------------------------------ Adreno 620 PDC (GMU)")
end = s.find("    # ------------------------------------------------------------------ display", start)
if start != -1 and end != -1:
    s = s[:start] + s[end:]
    print("removed r117 PDC cmd-db block")

# Drop any earlier A620 GPU block written back by CI.
for tag in ("A620 GPU bring-up (r118)", "A620 GPU bring-up (r119)"):
    i = s.find("    # -------------------------------------------------- " + tag)
    if i != -1:
        j = s.find("    # ------------------------------------------------------------------ display", i)
        if j != -1:
            s = s[:i] + s[j:]
            print("removed old block:", tag)

anchor = "    # ------------------------------------------------------------------ display\n"
assert anchor in s, "display anchor missing"
block = r'''    # -------------------------------------------------- A620 GPU bring-up (r120)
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

    # Watchdog state + include
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """#include <linux/devfreq.h>

#define GPU_PAS_ID 13
""",
         """#include <linux/devfreq.h>
#include <linux/workqueue.h>

#define GPU_PAS_ID 13

static struct delayed_work k7gpu_wd;
static atomic_t k7gpu_hw_active = ATOMIC_INIT(0);

static void k7gpu_wd_work(struct work_struct *work)
{
\tif (atomic_cmpxchg(&k7gpu_hw_active, 1, 0) == 1)
\t\tpanic("K7GPU: hw_init stuck for 3s (GPU register access hang)");
}
""")

    # a6xx_set_hwcg(): A620 GMU AO clock gating settings (GMU writes only)
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\tif (!adreno_gpu->info->hwcg)
\t\treturn;

\tif (adreno_is_a630(adreno_gpu))""",
         """\tif (!adreno_gpu->info->hwcg)
\t\treturn;

\tif (adreno_is_a620(adreno_gpu)) {
\t\tgmu_write(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_MODE_CNTL,
\t\t\t  state ? 0x00020202 : 0);
\t\tgmu_write(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_DELAY_CNTL,
\t\t\t  state ? 0x00010111 : 0);
\t\tgmu_write(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_HYST_CNTL,
\t\t\t  state ? 0x00005555 : 0);
\t}

\tif (adreno_is_a630(adreno_gpu))""")

    # a6xx_hw_init(): watchdog + OOB check + GBIF halt clear (writes only)
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\t/* Make sure the GMU keeps the GPU on while we set it up */
\ta6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);

\tgpu_write(gpu, REG_A6XX_RBBM_SECVID_TSB_CNTL, 0);""",
         """\tINIT_DELAYED_WORK(&k7gpu_wd, k7gpu_wd_work);
\tatomic_set(&k7gpu_hw_active, 1);
\tschedule_delayed_work(&k7gpu_wd, 3 * HZ);
\tdev_err(&gpu->pdev->dev, "K7GPU: r120 hw_init start\\n");

\t/* Make sure the GMU keeps the GPU on while we set it up */
\tret = a6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);
\tif (ret) {
\t\tdev_err(&gpu->pdev->dev, "K7GPU: OOB GPU_SET failed %d\\n", ret);
\t\tatomic_set(&k7gpu_hw_active, 0);
\t\tcancel_delayed_work(&k7gpu_wd);
\t\treturn ret;
\t}
\tdev_err(&gpu->pdev->dev, "K7GPU: OOB GPU_SET ok\\n");

\tif (a6xx_has_gbif(adreno_gpu)) {
\t\tgpu_write(gpu, REG_A6XX_GBIF_HALT, 0);
\t\tgpu_write(gpu, REG_A6XX_RBBM_GBIF_HALT, 0);
\t\tdev_err(&gpu->pdev->dev, "K7GPU: GBIF halt cleared (writes only)\\n");
\t}

\tgpu_write(gpu, REG_A6XX_RBBM_SECVID_TSB_CNTL, 0);""")

    # A620 prim_fifo_threshold = 0x00010000 (PC_DBG_ECO_CNTL)
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\t/* Setting the primFifo thresholds default values */
\tif (adreno_is_a650(adreno_gpu))
\t\tgpu_write(gpu, REG_A6XX_PC_DBG_ECO_CNTL, 0x00300000);
\telse if (adreno_is_a640(adreno_gpu))""",
         """\t/* Setting the primFifo thresholds default values */
\tif (adreno_is_a620(adreno_gpu))
\t\tgpu_write(gpu, REG_A6XX_PC_DBG_ECO_CNTL, 0x00010000);
\telse if (adreno_is_a650(adreno_gpu))
\t\tgpu_write(gpu, REG_A6XX_PC_DBG_ECO_CNTL, 0x00300000);
\telse if (adreno_is_a640(adreno_gpu))""")

    # pre-CP marker (printk only; no GPU readback)
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\t/* Enable the SQE_to start the CP engine */
\tgpu_write(gpu, REG_A6XX_CP_SQE_CNTL, 1);""",
         """\tdev_err(&gpu->pdev->dev, "K7GPU: pre-cp writes done (no readback)\\n");

\t/* Enable the SQE_to start the CP engine */
\tgpu_write(gpu, REG_A6XX_CP_SQE_CNTL, 1);""")

    # a6xx_cp_init(): only GMU reads on timeout (no GPU core reads)
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\ta6xx_flush(gpu, ring);
\treturn a6xx_idle(gpu, ring) ? 0 : -EINVAL;
}""",
         """\ta6xx_flush(gpu, ring);
\tif (a6xx_idle(gpu, ring))
\t\treturn 0;

\tdev_err(&gpu->pdev->dev, "K7GPU: cp_init fail (GMU-only dump)\\n");
\t{
\t\tstruct a6xx_gmu *gmu = &to_a6xx_gpu(to_adreno_gpu(gpu))->gmu;

\t\tdev_err(&gpu->pdev->dev,
\t\t\t"K7GPU: gmu pwr=%08x intr=%08x ao=%08x cgc=%08x/%08x/%08x\\n",
\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_CX_GMU_RPMH_POWER_STATE),
\t\t\tgmu_read(gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO),
\t\t\tgmu_read(gmu, REG_A6XX_GMU_AO_HOST_INTERRUPT_STATUS),
\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_MODE_CNTL),
\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_DELAY_CNTL),
\t\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_AO_GMU_CGC_HYST_CNTL));
\t}

\treturn -EINVAL;
}""")

    # Ensure every hw_init exit cancels the watchdog.
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\t\t\tif (IS_ERR(a6xx_gpu->shadow))
\t\t\t\treturn PTR_ERR(a6xx_gpu->shadow);""",
         """\t\t\tif (IS_ERR(a6xx_gpu->shadow)) {
\t\t\t\tret = PTR_ERR(a6xx_gpu->shadow);
\t\t\t\tgoto out;
\t\t\t}""")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\t\ta6xx_flush(gpu, gpu->rb[0]);
\t\tif (!a6xx_idle(gpu, gpu->rb[0]))
\t\t\treturn -EINVAL;""",
         """\t\ta6xx_flush(gpu, gpu->rb[0]);
\t\tif (!a6xx_idle(gpu, gpu->rb[0])) {
\t\t\tret = -EINVAL;
\t\t\tgoto out;
\t\t}""")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\t} else {
\t\treturn ret;
\t}

out:
\t/*
\t * Tell the GMU that we are done touching the GPU and it can start power""",
         """\t} else {
\t\tgoto out;
\t}

out:
\tatomic_set(&k7gpu_hw_active, 0);
\tcancel_delayed_work(&k7gpu_wd);
\t/*
\t * Tell the GMU that we are done touching the GPU and it can start power""")

'''
s = s.replace(anchor, block + anchor, 1)
open(p, "w", encoding="utf-8").write(s)
print("a620_gpu_inject r120 injected")
