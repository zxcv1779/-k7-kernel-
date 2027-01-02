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
    "ZW5kX3N0YXJ0KHN0cnVjdCBhNnh4X2dtdSAqZ211KTtcbiIpCgogICAgZWRpdChyb290LCBncHUsCiAgICAgICAgICJcdC8qIE1h"
    "a2Ugc3VyZSB0aGUgR01VIGtlZXBzIHRoZSBHUFUgb24gd2hpbGUgd2Ugc2V0IGl0IHVwICovXG4iCiAgICAgICAgICJcdGE2eHhf"
    "Z211X3NldF9vb2IoJmE2eHhfZ3B1LT5nbXUsIEdNVV9PT0JfR1BVX1NFVCk7XG4iLAogICAgICAgICAiXHQvKiBNYWtlIHN1cmUg"
    "dGhlIEdNVSBrZWVwcyB0aGUgR1BVIG9uIHdoaWxlIHdlIHNldCBpdCB1cCAqL1xuIgogICAgICAgICAiXHRhNnh4X2dtdV9zZXRf"
    "b29iKCZhNnh4X2dwdS0+Z211LCBHTVVfT09CX0dQVV9TRVQpO1xuIgogICAgICAgICAiXHR7XG4iCiAgICAgICAgICJcdFx0aW50"
    "IGs3cjEzNF9yZXQ7XG4iCiAgICAgICAgICJcdFx0dTMyIGs3cjEzNF9neDtcbiIKICAgICAgICAgIlx0XHRrN3IxMzRfZ3ggPSBn"
    "bXVfcmVhZCgmYTZ4eF9ncHUtPmdtdSwgUkVHX0E2WFhfR01VX1NQVFBSQUNfUFdSX0NMS19TVEFUVVMpO1xuIgogICAgICAgICAi"
    "XHRcdGRldl9lcnIoJmdwdS0+cGRldi0+ZGV2LCBcIks3R1BVOiByMTM0IHBvc3Rfb29iIGd4PSUwOHhcXG5cIiwgazdyMTM0X2d4"
    "KTtcbiIKICAgICAgICAgIlx0XHRrN3IxMzRfcmV0ID0gYTZ4eF9oZmlfc2VuZF9zdGFydCgmYTZ4eF9ncHUtPmdtdSk7XG4iCiAg"
    "ICAgICAgICJcdFx0azdyMTM0X2d4ID0gZ211X3JlYWQoJmE2eHhfZ3B1LT5nbXUsIFJFR19BNlhYX0dNVV9TUFRQUkFDX1BXUl9D"
    "TEtfU1RBVFVTKTtcbiIKICAgICAgICAgIlx0XHRkZXZfZXJyKCZncHUtPnBkZXYtPmRldiwgXCJLN0dQVTogcjEzNCBwb3N0X3N0"
    "YXJ0IHJldD0lZCBneD0lMDh4XFxuXCIsIGs3cjEzNF9yZXQsIGs3cjEzNF9neCk7XG4iCiAgICAgICAgICJcdH1cbiIpCg=="
).decode()

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8", errors="surrogateescape").read()
call_anchor = "    k7_r133_gpufix(root)\n"
assert s.count(call_anchor) == 1, "r133 call anchor missing: %d" % s.count(call_anchor)
if "def k7_r134_gpufix(root):" not in s:
    end_anchor = 'if __name__ == "__main__":\n'
    assert s.count(end_anchor) == 1, "end anchor missing"
    s = s.replace(end_anchor, NEW_FUNC + "\n" + end_anchor, 1)
    print("a620_gpu_inject r134 function injected")
s = s.replace("    k7_r134_gpufix(root)\n", "")
s = s.replace(call_anchor, call_anchor + "    k7_r134_gpufix(root)\n", 1)
open(p, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("a620_gpu_inject r134 call order fixed")