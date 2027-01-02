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
