#!/usr/bin/env python3
"""r124: trim r123's early-boot-regressing edits from apply.py.

r123 injected:
  - arm-smmu.c runtime-PM hack -> caused early boot hang/fastboot regression
  - sm7250.dtsi gpu_smmu extra vote clock -> only usable with newly built DTB
r124 keeps PDC VRM / WFI / PC ECO bit9 / GBIF changes and drops those two.
"""
import os

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8").read()

if "A620 GPU bring-up (r124)" in s:
    print("a620_gpu_inject r124 already applied")
    raise SystemExit(0)

if "A620 GPU bring-up (r123)" not in s:
    raise SystemExit("r123 block not found in apply.py; cannot trim")

i = s.index("    # sm7250.dtsi: gpu_smmu also needs")
j = s.index("    # ------------------------------------------------------------------ display\n", i)
s = s[:i] + s[j:]
s = s.replace("A620 GPU bring-up (r123)", "A620 GPU bring-up (r124)")
s = s.replace("K7 GPU r123 optional ops bitmask", "K7 GPU r124 optional ops bitmask")
s = s.replace("K7GPU: r123 hw_init ops=%d", "K7GPU: r124 hw_init ops=%d")
open(p, "w", encoding="utf-8").write(s)
print("a620_gpu_inject r124 trimmed r123 arm-smmu/dtsi edits")
