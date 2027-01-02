#!/usr/bin/env python3
"""r126 fix: repair remote k510/apply.py wptr expression in fail-dump code.

k510/apply.py is already r126 (CI committed generated apply.py). 5.10
struct msm_rbmemptrs has no wptr; replace with soft ring index.
"""
import os

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8").read()
bad = "ring->memptrs->wptr"
good = "(u32)(ring->next - ring->start)"
if bad in s:
    assert s.count(bad) == 1, s.count(bad)
    s = s.replace(bad, good)
    open(p, "w", encoding="utf-8").write(s)
    print("a620_gpu_inject r126 wptr fix applied")
elif good in s:
    print("a620_gpu_inject r126 wptr already fixed")
else:
    raise SystemExit("r126 apply.py marker missing; cannot patch wptr")
