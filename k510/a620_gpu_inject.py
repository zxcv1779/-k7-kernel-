#!/usr/bin/env python3
"""A620 GPU bring-up (r118): clear stale GBIF halt, add A620 catalog knobs.

Rebuilt on top of r116 (no cmd-db PDC rewrite): r117 showed that only
changing the PDC resource reads made the boot black-screen hang, while the
cmd-db values are identical to the 5.10 hardcoded ones anyway.  This injects
the remaining differences between the 5.10 driver and the mainline v5
"Add Adreno 620" support that are relevant to the CP init timeout:

  * clear GBIF_HALT / RBBM_GBIF_HALT at hw_init (mainline does this before
    any GPU register setup; 5.10 only halts and clears GBIF on shutdown and
    never clears a halt left behind by the previous owner of the GPU)
  * A620 prim_fifo_threshold (PC_DBG_ECO_CNTL = 0x00010000)
  * GMU AO CGC registers for A620 (mode 0x00020202, delay 0x10111, hyst 0x5555)
  * FALNEXT_INTF vote and CM3_CFG = 0x4052 on A620
  * register dumps around OOB/GBIF/GMU resume and on CP init timeout
"""
import os

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8").read()
if "A620 GPU bring-up (r118)" in s:
    print("a620_gpu_inject already applied")
    raise SystemExit(0)

# Drop the r117 cmd-db PDC block (restore the 5.10 hardcoded PDC addresses).
start = s.find("    # ------------------------------------------------------ Adreno 620 PDC (GMU)")
end = s.find("    # ------------------------------------------------------------------ display", start)
if start != -1 and end != -1:
    s = s[:start] + s[end:]
    print("removed r117 PDC cmd-db block")

anchor = "    # ------------------------------------------------------------------ display\n"
assert anchor in s, "display anchor missing"
block = r'''    # -------------------------------------------------- A620 GPU bring-up (r118)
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

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gmu.xml.h",
         "#define REG_A6XX_GPU_GMU_CX_GMU_CX_FAL_INTF\t\t\t0x000050f0\n",
         "#define REG_A6XX_GPU_GMU_CX_GMU_CX_FAL_INTF\t\t\t0x000050f0\n\n"
         "#define REG_A6XX_GPU_GMU_CX_GMU_CX_FALNEXT_INTF\t\t0x000050f1\n")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx.xml.h",
         "#define REG_A6XX_RBBM_INT_0_STATUS\t\t\t\t0x00000201\n",
         "#define REG_A6XX_RBBM_GBIF_HALT\t\t\t\t\t0x00000016\n\n"
         "#define REG_A6XX_RBBM_INT_0_STATUS\t\t\t\t0x00000201\n")

    # a6xx_set_hwcg(): A620 GMU AO clock gating settings (as downstream/mainline)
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

    # a6xx_hw_init(): check OOB, clear stale GBIF halt, log state
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\t/* Make sure the GMU keeps the GPU on while we set it up */
\ta6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);

\tgpu_write(gpu, REG_A6XX_RBBM_SECVID_TSB_CNTL, 0);""",
         """\t/* Make sure the GMU keeps the GPU on while we set it up */
\tret = a6xx_gmu_set_oob(&a6xx_gpu->gmu, GMU_OOB_GPU_SET);
\tif (ret) {
\t\tdev_err(&gpu->pdev->dev, "K7GPU: OOB GPU_SET failed %d\\n", ret);
\t\treturn ret;
\t}

\tdev_err(&gpu->pdev->dev,
\t\t"K7GPU: hw_init enter RBBM_STATUS=%08x GMU_PWR_STATE=%08x\\n",
\t\tgpu_read(gpu, REG_A6XX_RBBM_STATUS),
\t\tgmu_read(&a6xx_gpu->gmu, REG_A6XX_GPU_GMU_CX_GMU_RPMH_POWER_STATE));

\tif (a6xx_has_gbif(adreno_gpu)) {
\t\tgpu_write(gpu, REG_A6XX_GBIF_HALT, 0);
\t\tgpu_read(gpu, REG_A6XX_GBIF_HALT);
\t\tgpu_write(gpu, REG_A6XX_RBBM_GBIF_HALT, 0);
\t\tgpu_read(gpu, REG_A6XX_RBBM_GBIF_HALT);
\t\tdev_err(&gpu->pdev->dev,
\t\t\t"K7GPU: GBIF_HALT=%08x ack=%08x RBBM_GBIF_HALT=%08x\\n",
\t\t\tgpu_read(gpu, REG_A6XX_GBIF_HALT),
\t\t\tgpu_read(gpu, REG_A6XX_GBIF_HALT_ACK),
\t\t\tgpu_read(gpu, REG_A6XX_RBBM_GBIF_HALT));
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

    # a6xx_hw_init(): dump GPU regs just before enabling CP
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\t/* Enable the SQE_to start the CP engine */
\tgpu_write(gpu, REG_A6XX_CP_SQE_CNTL, 1);

\tret = a6xx_cp_init(gpu);
\tif (ret)
\t\tgoto out;""",
         """\tdev_err(&gpu->pdev->dev,
\t\t"K7GPU: pre-cp RB_BASE=%08x SQE_BASE=%08x RB_CNTL=%08x SQE_CNTL=%08x RBBM_STATUS=%08x\\n",
\t\tgpu_read(gpu, REG_A6XX_CP_RB_BASE),
\t\tgpu_read(gpu, REG_A6XX_CP_SQE_INSTR_BASE_LO),
\t\tgpu_read(gpu, REG_A6XX_CP_RB_CNTL),
\t\tgpu_read(gpu, REG_A6XX_CP_SQE_CNTL),
\t\tgpu_read(gpu, REG_A6XX_RBBM_STATUS));

\t/* Enable the SQE_to start the CP engine */
\tgpu_write(gpu, REG_A6XX_CP_SQE_CNTL, 1);

\tret = a6xx_cp_init(gpu);
\tif (ret)
\t\tgoto out;""")

    # a6xx_cp_init(): register dump on timeout
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gpu.c",
         """\ta6xx_flush(gpu, ring);
\treturn a6xx_idle(gpu, ring) ? 0 : -EINVAL;
}""",
         """\ta6xx_flush(gpu, ring);
\tif (a6xx_idle(gpu, ring))
\t\treturn 0;

\tdev_err(&gpu->pdev->dev,
\t\t"K7GPU: cp_init fail RBBM_STATUS=%08x RBBM_INT0=%08x CP_INT=%08x "
\t\t"RB_CNTL=%08x RB_WPTR=%08x RB_RPTR=%08x RB_BASE=%08x RPTR_ADDR=%08x "
\t\t"SQE_BASE=%08x SQE_CNTL=%08x CP_AHB=%08x CP_APRIV=%08x\\n",
\t\tgpu_read(gpu, REG_A6XX_RBBM_STATUS),
\t\tgpu_read(gpu, REG_A6XX_RBBM_INT_0_STATUS),
\t\tgpu_read(gpu, REG_A6XX_CP_INTERRUPT_STATUS),
\t\tgpu_read(gpu, REG_A6XX_CP_RB_CNTL),
\t\tgpu_read(gpu, REG_A6XX_CP_RB_WPTR),
\t\tgpu_read(gpu, REG_A6XX_CP_RB_RPTR),
\t\tgpu_read(gpu, REG_A6XX_CP_RB_BASE),
\t\tgpu_read(gpu, REG_A6XX_CP_RB_RPTR_ADDR_LO),
\t\tgpu_read(gpu, REG_A6XX_CP_SQE_INSTR_BASE_LO),
\t\tgpu_read(gpu, REG_A6XX_CP_SQE_CNTL),
\t\tgpu_read(gpu, REG_A6XX_CP_AHB_CNTL),
\t\tgpu_read(gpu, REG_A6XX_CP_APRIV_CNTL));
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

    # a6xx_gmu_fw_start(): A620 FALNEXT vote + CM3_CFG
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gmu.c",
         """\tif (adreno_is_a650(adreno_gpu))
\t\tgmu_write(gmu, REG_A6XX_GPU_GMU_CX_GMU_CX_FAL_INTF, 1);""",
         """\tif (adreno_is_a650(adreno_gpu)) {
\t\tgmu_write(gmu, REG_A6XX_GPU_GMU_CX_GMU_CX_FAL_INTF, 1);
\t\tif (adreno_is_a620(adreno_gpu))
\t\t\tgmu_write(gmu, REG_A6XX_GPU_GMU_CX_GMU_CX_FALNEXT_INTF, 1);
\t}""")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gmu.c",
         """\tgmu_write(gmu, REG_A6XX_GMU_CM3_FW_INIT_RESULT, 0);
\tgmu_write(gmu, REG_A6XX_GMU_CM3_BOOT_CONFIG, 0x02);""",
         """\tgmu_write(gmu, REG_A6XX_GMU_CM3_FW_INIT_RESULT, 0);
\tgmu_write(gmu, REG_A6XX_GMU_CM3_BOOT_CONFIG, 0x02);
\tif (adreno_is_a620(adreno_gpu))
\t\tgmu_write(gmu, REG_A6XX_GMU_CM3_CFG, 0x4052);""")

    # a6xx_gmu_resume(): log GMU state right after HFI start
    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gmu.c",
         """\tret = a6xx_hfi_start(gmu, status);
\tif (ret)
\t\tgoto out;

\t/*
\t * Turn on the GMU firmware fault interrupt after we know the boot""",
         """\tret = a6xx_hfi_start(gmu, status);
\tif (ret)
\t\tgoto out;

\tdev_err(gmu->dev, "K7GPU: hfi_start ok status=%d gmu_pwr=%08x gmu_intr=%08x\\n",
\t\tstatus,
\t\tgmu_read(gmu, REG_A6XX_GPU_GMU_CX_GMU_RPMH_POWER_STATE),
\t\tgmu_read(gmu, REG_A6XX_GMU_GMU2HOST_INTR_INFO));

\t/*
\t * Turn on the GMU firmware fault interrupt after we know the boot""")

'''
s = s.replace(anchor, block + anchor, 1)
open(p, "w", encoding="utf-8").write(s)
print("a620_gpu_inject injected")
