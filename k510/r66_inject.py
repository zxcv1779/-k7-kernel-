#!/usr/bin/env python3
"""r66: force fbcon_fb_registered early-return patch (r65 k7add was skipped by its duplicate guard)."""
import os

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8").read()
if "K7DBG r66_inject" in s:
    print("r66_inject already applied")
    raise SystemExit(0)

key = "r65 skip fbcon takeover"
j = s.index(key)
nl = s.index("\n", j) + 1
block = r'''    # --- K7DBG r66_inject: force-insert early return (k7add guard skipped it in run31)
    _fbcon_p = os.path.join(root, FC)
    _fbcon_s = open(_fbcon_p, encoding="utf-8").read()
    _fbcon_a = "\tpr_info(\"K7DBG: fbcon_registered entry node=%d\\n\", info->node);\n"
    if "K7DBG: r65 skip fbcon takeover" not in _fbcon_s and _fbcon_a in _fbcon_s:
        _fbcon_s = _fbcon_s.replace(_fbcon_a, _fbcon_a + "\tpr_info(\"K7DBG: r65 skip fbcon takeover\\n\");\n\treturn 0;\n", 1)
        open(_fbcon_p, "w", encoding="utf-8").write(_fbcon_s)
        print("K7DBG r66 forced fbcon skip")
    else:
        print("K7DBG r66 fbcon skip already present or anchor missing")
'''
s = s[:nl] + block + s[nl:]
open(p, "w", encoding="utf-8").write(s)
print("r66_inject OK, new size", len(s))
