#!/usr/bin/env python3
"""A620 PDC: program the GMU PDC sequencer from cmd-db RPMh addresses.

The mainline "Add Adreno 620" series found that A620 does not get its PDC
sequencer programmed by AOP (unlike the rest of the A650 family) and that
the xo/mx/cx RPMh resource addresses must be read from cmd-db.  Without
this the RSC does not ack the second power-up (GPU OOB GPU_SET) and the
GMU stops responding, leaving a6xx_cp_init with a ringbuffer timeout (-22).
"""
import os

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8").read()
if "Adreno 620 PDC (GMU)" in s:
    print("a620_pdc_inject already applied")
    raise SystemExit(0)

anchor = "    # ------------------------------------------------------------------ display\n"
assert anchor in s, "display anchor missing"
block = r'''    # ------------------------------------------------------ Adreno 620 PDC (GMU)
    # Unlike the rest of the A650 family, A620 does not get its PDC sequencer
    # programmed by AOP; it also uses RPMh resource addresses that differ from
    # the legacy hardcoded 0x30010/0x30000/0x300a0 values.  Without the
    # cmd-db based PDC setup the RSC never acks the second power-up (GPU OOB
    # GPU_SET) and the GMU stops responding (mainline "Add Adreno 620" v5).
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
\treturn gpu->revn == 650 && gpu->rev.core == 6 &&
\t       gpu->rev.major == 2 && gpu->rev.minor == 0;
}""")

    edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gmu.c",
         """\tvoid __iomem *pdcptr = a6xx_gmu_get_mmio(pdev, "gmu_pdc");
\tvoid __iomem *seqptr = a6xx_gmu_get_mmio(pdev, "gmu_pdc_seq");
\tuint32_t pdc_address_offset;

\tif (!pdcptr || !seqptr)
\t\tgoto err;

\tif (adreno_is_a618(adreno_gpu) || adreno_is_a640(adreno_gpu))
\t\tpdc_address_offset = 0x30090;
\telse if (adreno_is_a650(adreno_gpu))
\t\tpdc_address_offset = 0x300a0;
\telse
\t\tpdc_address_offset = 0x30080;
""",
         """\tvoid __iomem *pdcptr = a6xx_gmu_get_mmio(pdev, "gmu_pdc");
\tvoid __iomem *seqptr = a6xx_gmu_get_mmio(pdev, "gmu_pdc_seq");
\tuint32_t pdc_address_offset;
\tu32 mx_addr = cmd_db_read_addr("mx.lvl");
\tu32 cx_addr = cmd_db_read_addr("cx.lvl");
\tu32 xo_addr = cmd_db_read_addr("xo.lvl");

\tif (!pdcptr || !seqptr)
\t\tgoto err;

\t/* RPMh resource addresses come from cmd-db on SM7250 */
\tif (!mx_addr)
\t\tmx_addr = 0x30010;
\tif (!cx_addr)
\t\tcx_addr = 0x30000;

\tif (adreno_is_a618(adreno_gpu) || adreno_is_a640(adreno_gpu))
\t\tpdc_address_offset = 0x30090;
\telse if (adreno_is_a650(adreno_gpu))
\t\tpdc_address_offset = 0x300a0;
\telse
\t\tpdc_address_offset = 0x30080;

\tif (xo_addr)
\t\tpdc_address_offset = xo_addr;

\tif (adreno_is_a620(adreno_gpu) && !xo_addr)
\t\tDRM_DEV_ERROR(gmu->dev, "missing PDC cmd-db xo address\\n");
""")

    for old, new in (
        ("pdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD0_ADDR, 0x30010);",
         "pdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD0_ADDR, mx_addr);"),
        ("pdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD0_ADDR + 4, 0x30000);",
         "pdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS1_CMD0_ADDR + 4, cx_addr);"),
        ("pdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD0_ADDR, 0x30010);",
         "pdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD0_ADDR, mx_addr);"),
        ("pdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD0_ADDR + 4, 0x30000);",
         "pdc_write(pdcptr, REG_A6XX_PDC_GPU_TCS3_CMD0_ADDR + 4, cx_addr);"),
    ):
        edit(root, "drivers/gpu/drm/msm/adreno/a6xx_gmu.c", old, new)

'''
s = s.replace(anchor, block + anchor, 1)
open(p, "w", encoding="utf-8").write(s)
print("a620_pdc_inject injected")
