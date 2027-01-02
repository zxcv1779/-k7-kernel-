import os
import base64

NEW_FUNC = base64.b64decode(
    "ZGVmIGs3X3IxMzRfZ3B1Zml4KHJvb3QpOgogICAgIyBLNyByMTM0OiBhbGlnbiB2ZW5kb3Igb3JkZXIgLSBPT0IgR1BVX1NFVCBm"
    "aXJzdCwgdGhlbiBIMkZfTVNHX1NUQVJULgogICAgaGZpID0gImRyaXZlcnMvZ3B1L2RybS9tc20vYWRyZW5vL2E2eHhfaGZpLmMi"
    "CiAgICBncHUgPSAiZHJpdmVycy9ncHUvZHJtL21zbS9hZHJlbm8vYTZ4eF9ncHUuYyIKICAgIGhkciA9ICJkcml2ZXJzL2dwdS9k"
    "cm0vbXNtL2FkcmVuby9hNnh4X2dtdS5oIgoKICAgIGVkaXQocm9vdCwgaGZpLAogICAgICAgICAic3RhdGljIGludCBhNnh4X2hm"
    "aV9zZW5kX3N0YXJ0KHN0cnVjdCBhNnh4X2dtdSAqZ211KVxuIiwKICAgICAgICAgImludCBhNnh4X2hmaV9zZW5kX3N0YXJ0KHN0"
    "cnVjdCBhNnh4X2dtdSAqZ211KVxuIikKCiAgICBlZGl0KHJvb3QsIGhmaSwKICAgICAgICAgIlx0LypcbiIKICAgICAgICAgIlx0"
    "ICogRG93bnN0cmVhbSBkcml2ZXIgc2VuZHMgdGhpcyBpbiBpdHMgXCJhNnh4X2h3X2luaXRcIiBlcXVpdmFsZW50LFxuIgogICAg"
    "ICAgICAiXHQgKiBidXQgc2VlbXMgdG8gYmUgbm8gaGFybSBpbiBzZW5kaW5nIGl0IGhlcmVcbiIKICAgICAgICAgIlx0ICovXG4i"
    "CiAgICAgICAgICJcdHJldCA9IGE2eHhfaGZpX3NlbmRfc3RhcnQoZ211KTtcbiIKICAgICAgICAgIlx0aWYgKHJldClcbiIKICAg"
    "ICAgICAgIlx0XHRyZXR1cm4gcmV0O1xuIiwKICAgICAgICAgIlx0LyogSzcgcjEzNDogZGVmZXIgSDJGX01TR19TVEFSVCB0byBh"
    "Nnh4X2h3X2luaXQgYWZ0ZXIgR1BVX1NFVCBPT0IgKi9cbiIpCgogICAgZWRpdChyb290LCBoZHIsCiAgICAgICAgICJpbnQgYTZ4"
    "eF9oZmlfc3RhcnQoc3RydWN0IGE2eHhfZ211ICpnbXUsIGludCBib290X3N0YXRlKTtcbiIsCiAgICAgICAgICJpbnQgYTZ4eF9o"
    "Zmlfc3RhcnQoc3RydWN0IGE2eHhfZ211ICpnbXUsIGludCBib290X3N0YXRlKTtcbiIKICAgICAgICAgImludCBhNnh4X2hmaV9z"
    "ZW5kX3N0YXJ0KHN0cnVjdCBhNnh4X2dtdSAqZ211KTtcbiIpCgogICAgZWRpdChyb290LCBncHUsCiAgICAgICAgICJcdFx0azdf"
    "cjEzMV9neGZpeChncHUsIGE2eHhfZ3B1KTtcbiIsCiAgICAgICAgICJcdFx0azdfcjEzMV9neGZpeChncHUsIGE2eHhfZ3B1KTtc"
    "biIKICAgICAgICAgIlx0XHR7XG4iCiAgICAgICAgICJcdFx0XHRpbnQgazdyMTM0X3JldDtcbiIKICAgICAgICAgIlx0XHRcdHUz"
    "MiBrN3IxMzRfZ3g7XG4iCiAgICAgICAgICJcdFx0XHRrN3IxMzRfZ3ggPSBnbXVfcmVhZCgmYTZ4eF9ncHUtPmdtdSwgUkVHX0E2"
    "WFhfR01VX1NQVFBSQUNfUFdSX0NMS19TVEFUVVMpO1xuIgogICAgICAgICAiXHRcdFx0ZGV2X2VycigmZ3B1LT5wZGV2LT5kZXYs"
    "IFwiSzdHUFU6IHIxMzQgcG9zdF9vb2IgZ3g9JTA4eFxcblwiLCBrN3IxMzRfZ3gpO1xuIgogICAgICAgICAiXHRcdFx0azdyMTM0"
    "X3JldCA9IGE2eHhfaGZpX3NlbmRfc3RhcnQoJmE2eHhfZ3B1LT5nbXUpO1xuIgogICAgICAgICAiXHRcdFx0azdyMTM0X2d4ID0g"
    "Z211X3JlYWQoJmE2eHhfZ3B1LT5nbXUsIFJFR19BNlhYX0dNVV9TUFRQUkFDX1BXUl9DTEtfU1RBVFVTKTtcbiIKICAgICAgICAg"
    "Ilx0XHRcdGRldl9lcnIoJmdwdS0+cGRldi0+ZGV2LCBcIks3R1BVOiByMTM0IHBvc3Rfc3RhcnQgcmV0PSVkIGd4PSUwOHhcXG5c"
    "IiwgazdyMTM0X3JldCwgazdyMTM0X2d4KTtcbiIKICAgICAgICAgIlx0XHR9XG4iKQo="
).decode()

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8", errors="surrogateescape").read()
call_anchor = "    k7_r133_gpufix(root)\n"
assert s.count(call_anchor) == 1, "r133 call anchor missing: %d" % s.count(call_anchor)
marker = "def k7_r134_gpufix(root):"
if marker in s:
    i = s.index(marker)
    j = s.index("\nif __name__", i)
    s = s[:i] + NEW_FUNC + "\n" + s[j:]
    print("a620_gpu_inject r134 function replaced")
else:
    end_anchor = 'if __name__ == "__main__":\n'
    assert s.count(end_anchor) == 1, "end anchor missing"
    s = s.replace(end_anchor, NEW_FUNC + "\n" + end_anchor, 1)
    print("a620_gpu_inject r134 function injected")
s = s.replace("    k7_r134_gpufix(root)\n", "")
s = s.replace(call_anchor, call_anchor + "    k7_r134_gpufix(root)\n", 1)
open(p, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("a620_gpu_inject r134 call order fixed")