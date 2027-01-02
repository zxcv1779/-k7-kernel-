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
