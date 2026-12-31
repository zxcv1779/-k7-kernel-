#!/usr/bin/env python3
"""r65: restore normal console locking and skip fbcon takeover to let boot continue past fbcon_init hang."""
import os

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8").read()
if "K7DBG r65_inject" in s:
    print("r65_inject already applied")
    raise SystemExit(0)

old_lockless = '"static bool lockless_register_fb = true; /* K7DBG r64: debug console lock */\\n")'
new_lockless = '"static bool lockless_register_fb;\\n")'
assert old_lockless in s, "lockless anchor not found"
s = s.replace(old_lockless, new_lockless, 1)

anchor = '    print("OK: SM7250 5.10 patches applied to", root)\n'
block = r'''    # --- K7DBG r65_inject: skip fbcon takeover (hang happens after fbcon_init -> fb_set_par success)
    FC = "drivers/video/fbdev/core/fbcon.c"
    k7add(FC,
        "int fbcon_fb_registered(struct fb_info *info)\n{\n\tint ret = 0, i, idx;\n\n\tpr_info(\"K7DBG: fbcon_registered entry node=%d\\n\", info->node);\n",
        "int fbcon_fb_registered(struct fb_info *info)\n{\n\tint ret = 0, i, idx;\n\n\tpr_info(\"K7DBG: fbcon_registered entry node=%d\\n\", info->node);\n"
        "\tpr_info(\"K7DBG: r65 skip fbcon takeover\\n\");\n\treturn 0;\n")

'''
assert anchor in s
s = s.replace(anchor, block + anchor, 1)
open(p, "w", encoding="utf-8").write(s)
print("r65_inject OK, new size", len(s))
