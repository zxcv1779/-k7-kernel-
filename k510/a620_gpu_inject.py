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
