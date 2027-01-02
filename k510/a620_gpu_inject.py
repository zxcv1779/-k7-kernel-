import os, base64, zlib
NEW_FUNCS = zlib.decompress(base64.b64decode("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")).decode()
p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8", errors="surrogateescape").read()
names = ("k7_r137_gpufix", "k7_r136_gpufix", "k7_r135_gpufix")
for name in names:
    marker = "def " + name + "(root):"
    while marker in s:
        i = s.index(marker)
        k = s.find("\ndef ", i + len(marker))
        e = s.find("\nif __name__", i + len(marker))
        if k == -1 or (e != -1 and e < k):
            k = e
        s = s[:i] + s[k+1:]
end_anchor = 'if __name__ == "__main__":\n'
assert s.count(end_anchor) == 1
s = s.replace(end_anchor, NEW_FUNCS + "\n" + end_anchor, 1)
call_anchor = "    k7_r134_gpufix(root)\n"
assert s.count(call_anchor) == 1, "r134 call anchor missing"
for name in names:
    s = s.replace("    " + name + "(root)\n", "")
calls = "".join("    " + n + "(root)\n" for n in ("k7_r135_gpufix", "k7_r136_gpufix", "k7_r137_gpufix"))
s = s.replace(call_anchor, call_anchor + calls, 1)
open(p, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("a620_gpu_inject r135+r136+r137 done")
