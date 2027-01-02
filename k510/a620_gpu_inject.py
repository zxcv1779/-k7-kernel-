#!/usr/bin/env python3
"""r127: add GPU/GMU power-up + GPUCC diagnostics to k510/apply.py."""
import os, sys, zlib, base64

B64 = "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"
FUNC = zlib.decompress(base64.b64decode(B64)).decode("utf-8")

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8", errors="surrogateescape").read()

bad = "ring->memptrs->wptr"
good = "(u32)(ring->next - ring->start)"
if bad in s:
    assert s.count(bad) == 1, s.count(bad)
    s = s.replace(bad, good)
    print("a620_gpu_inject r127 wptr fix applied")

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
