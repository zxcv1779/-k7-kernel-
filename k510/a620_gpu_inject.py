#!/usr/bin/env python3
"""r127: add GPU/GMU power-up + GPUCC diagnostics to k510/apply.py."""
import os, sys, zlib, base64

B64 = "eNrVWG1v2zYQ/t5fcdWQTOoU2+m2JHXnFF2QpUXbxLATtEBcEIpE21wkUSOpWMHQ/74j5XdLsp2mRRcgMsWXh/fy8O6ogPbh9pCI/eeHJGDewBacK6f5BPDPsqx3h6CHmsBiqUQa0VjBWfuqfvbhChI+omIvTSDx1BC8ONAjJycg6IBJRYWsIYABYlHChQIuwZNAuHxiegPcmtweJragoYsgTMjxxvovgZaeWtPgtb85i41kLqKHznSSxEk8obGduEBjnwcsHrSsVPX3jizsEYIL2bJkio2BpyiVvpdQy6kJ6gX2DKbPBfAwcCGmI9Q0l2UmilGhPxlcGjCyChYrG43VQVuBF2r4e8vIqh+JsHHtdfOg8dlxVhb7PFYsTunCQIyKyZrPU8RFyZwVWeBpC/ZXJREekxS692j/6DRjM6HQjP4QDCDsBEbjHaHV2ZEW7IAdu9oC180Xjc+5jRe3lEYeVCX0fGpPbOXC/mzaxA/WyNrOGSPBFLXlDGnRnEZyGkzMGeIuEqUzsw19rECwO6RbfZCk9UBE9UhGdS8QNOZ17yDLyCBKaz6uv57uYC8oZ/VU/RmcUQVqSHNa4zZ3NJTGTrpT833McHhW78XWMsBkI5KMRL6WJILfUBv7nJe4wH30Lf8t6OshlRQe6ESgw9bKVLZasw/n7B3HgqBRSV/Qf2TVgmh+QVS5IKB3BLlgm+n44kIPPY1KNk2kAZTVCIneVi1kaixQgnEjMg0/FfoHuxutnTDVjXPTuOOKYlfjKDPN87zpZ41JI+/p9eKe5RYK11PadK42gX5Ebq4V7ohsUiShok9YHNCsbLmZPjXZtT5MS13ausewD6+Mnfew1QScVomXEU/4ROs0Dznf+wBUvxDVX0SNpqjRFNV5mGP9KPCCQMCgn7V2tDf0MzLPjOtneBe2dtJK7yAGCW6Ijq9Eg9k9C+FquLJnOS4UDPvT0c0ho0rEjK9BnB67AVXGmObs2bt5SNIHau/4xpO0lqCVxqbaiCROoeW/zPc5bnmM0/A80XlVuyqJ9AvpI53NpoRmnq/sXSPevGRjoVzA/E8LJcB8ZL/tktNOh1x0yPnV+/f2eC/HKbQRHu1UxAhVMGosoTdEORsvAaOk5LNIJtGketB2IOBUxj8roJjmgHoivM/DpPvd9F7HeBYzxbzQwEDI+S3WSrptghULMh3FUBb8qSD9TI6yUAQltkf27Bni/A+cthGBtcjoPoE1DIuoOV5MG4Gkkk6d4EALZdheBQ3+1ICEdOD59w4U51ej1bDPZlrhIixfp/6oCI9j7umVN6NVymnbFy+e0zpJ1UzXl9VqFsYKd5s6gulSYL3NH5YR0A6GMybB45HAsnL+aGBRLKnJ9FmewEUSDddn8KUDkzfnj4vWqiIzmmCfO7VzekZeH3z6RLAWI932Zbvz+oS0P3bIyft3pHv5+vKq62yL1L4yaCc5aKf94Q1pX3w87Ri8U6esLkN25t4oJfcav38F5XMqIPqkpnwg/au4oAuOiePHld+K25ERSqwnwKKvEeyHdfYDBMP/528uupfk7fllBx9/XTg/esDZKLZjyuiOb0P6wqO4aY6zncmaa+5dWsf5hKuzmQkBTlG856lqllzKvqEYW1cQgso0opg1Y7pSOTzseMzFxK2uNo91Vh71pGx/TsqIsMzRz9t9YEjWfGD4icV+mAYU/ggxq2V1dLX2QW14vErCqrnLY4znEJsesQ/eLQWZCjr9wnBLaSKnfOcxjIYspDCiOjsDFmlYs65nPOc3eL8ZmwIvMtod2gsXF38a13ZPL53ysgszW156StiFfQd2d8dpxpNkcMP69uzm5OQ5yv22ulWlQVR1/tPKFtpXZMWVyLwYBnADDf21idEIvzbnLGvyKHmxHPRrU2SluJtmyy+PyM2NrzLzyEdltVcZQ0rMMuVN32MhEoXwGBmzac1/x1kAhDAe0Qie3R76PlKdcUEjL7Eb2a/Bi/1Go+FCI3uOv5Wlqu+XabQx63H3QTYIpC8m3+/mXgaZH3pRMnmRIyHVZNpNKifNWX/lydAljBeERm74BfVDPX1Hf3Fe6j3wnc0xfm8cFWHo3s0xfmsUynFUVvahA3gaa4cZJxRP+rLVGfiORC3Iw/8Bt/WA0w=="
FUNC = zlib.decompress(base64.b64decode(B64)).decode("utf-8")

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8", errors="surrogateescape").read()

bad = "ring->memptrs->wptr"
good = "(u32)(ring->next - ring->start)"
if bad in s:
    assert s.count(bad) == 1, s.count(bad)
    s = s.replace(bad, good)
    print("a620_gpu_inject r127 wptr fix applied")

badd = "a6xx_gmu_get_arc_level(&gpu->pdev->dev, gmu->gpu_freqs"
goodd = "a6xx_gmu_get_arc_level(&adreno_gpu->base.pdev->dev, gmu->gpu_freqs"
if badd in s:
    assert s.count(badd) == 1, s.count(badd)
    s = s.replace(badd, goodd)
    print("a620_gpu_inject r127 gmu arc device fix applied")

marker = "def k7_r127_diag(root):"
if marker not in s:
    call_anchor = '    print("OK: SM7250 5.10 patches applied to", root)\n'
    assert s.count(call_anchor) == 1, "call anchor missing"
    s = s.replace(call_anchor, "    k7_r127_diag(root)\n\n" + call_anchor, 1)
    end_anchor = 'if __name__ == "__main__":\n'
    assert s.count(end_anchor) == 1, "end anchor missing"
    s = s.replace(end_anchor, FUNC + "\n\n" + end_anchor, 1)
    print("a620_gpu_inject r127 diagnostics injected")
else:
    print("a620_gpu_inject r127 already present")

open(p, "w", encoding="utf-8", errors="surrogateescape").write(s)
