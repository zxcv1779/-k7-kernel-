#!/usr/bin/env python3
"""r125: fix GMU WFI_CONFIG register offset (word offset 0x5002, not vendor 0x1f802).

Vendor gmu_core_regwrite subtracts gmu2gpu_offset 0x1a800:
  A6XX_GMU_CX_GMU_WFI_CONFIG 0x1F802 - 0x1A800 = 0x5002.
Mainline gmu_write() also shifts offset << 2, so 0x1f802 became byte
0x7e008 (inside RSCC block) and hung/corrupted early GPU init.
"""
import os

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8").read()

if "A620 GPU bring-up (r125)" in s:
    print("a620_gpu_inject r125 already applied")
    raise SystemExit(0)

if "A620 GPU bring-up (r124)" not in s:
    raise SystemExit("r124 block not found in apply.py; cannot upgrade to r125")

assert s.count("0x0001f802") == 1, s.count("0x0001f802")
s = s.replace("0x0001f802", "0x00005002")
s = s.replace("A620 GPU bring-up (r124)", "A620 GPU bring-up (r125)")
s = s.replace("K7 GPU r124 optional ops bitmask", "K7 GPU r125 optional ops bitmask")
s = s.replace("K7GPU: r124 hw_init ops=%d", "K7GPU: r125 hw_init ops=%d")
open(p, "w", encoding="utf-8").write(s)
print("a620_gpu_inject r125 fixed WFI_CONFIG offset to 0x5002")
