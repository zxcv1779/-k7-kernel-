#!/usr/bin/env python3
"""Generate tools/fbkbd/font8x16.h from a Linux kernel lib/fonts/font_8x16.c."""
import re
import sys

src_path, out_path = sys.argv[1], sys.argv[2]
src = open(src_path, encoding="utf-8", errors="ignore").read()
i = src.find("fontdata_8x16")
assert i >= 0, "fontdata_8x16 not found in " + src_path
j = src.find("{", i)
k = src.find("};", j)
seg = re.sub(r"/\\*.*?\\*/", "", src[j + 1:k], flags=re.S)
vals = [int(x, 16) for x in re.findall(r"0x[0-9a-fA-F]{2}", seg)][:4096]
assert len(vals) == 4096, f"expected 4096 font bytes, got {len(vals)}"
with open(out_path, "w") as f:
    f.write("/* 8x16 VGA font, extracted from Linux lib/fonts/font_8x16.c (GPL-2.0) */\n")
    f.write("static const unsigned char font8x16[256*16] = {\n")
    for n in range(0, 4096, 16):
        f.write("  " + ",".join("0x%02x" % v for v in vals[n:n + 16]) + ",\n")
    f.write("};\n")
print(f"wrote {out_path}: 4096 bytes")
