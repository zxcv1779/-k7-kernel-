import os
import base64

NEW_FUNC = base64.b64decode(
    "ZGVmIGs3X3IxMzNfZ3B1Zml4KHJvb3QpOgogICAgIyBLNyByMTMzOiBtYWlubGluZSA3LjMvdmVuZG9yIG1pc3NpbmcgQTYyMCBH"
    "TVUgd3JpdGVzICsgZm9yY2UgaHdjZyBydW4uCiAgICBnbXUgPSAiZHJpdmVycy9ncHUvZHJtL21zbS9hZHJlbm8vYTZ4eF9nbXUu"
    "YyIKICAgIGdwdSA9ICJkcml2ZXJzL2dwdS9kcm0vbXNtL2FkcmVuby9hNnh4X2dwdS5jIgoKICAgIGVkaXQocm9vdCwgZ211LAog"
    "ICAgICAgICAiXHRpZiAoYWRyZW5vX2lzX2E2NTAoYWRyZW5vX2dwdSkpXG5cdFx0Z211X3dyaXRlKGdtdSwgUkVHX0E2WFhfR1BV"
    "X0dNVV9DWF9HTVVfQ1hfRkFMX0lOVEYsIDEpO1xuIiwKICAgICAgICAgIlx0aWYgKGFkcmVub19pc19hNjUwKGFkcmVub19ncHUp"
    "KSB7XG4iCiAgICAgICAgICJcdFx0Z211X3dyaXRlKGdtdSwgUkVHX0E2WFhfR1BVX0dNVV9DWF9HTVVfQ1hfRkFMX0lOVEYsIDEp"
    "O1xuIgogICAgICAgICAiXHRcdGlmIChhZHJlbm9faXNfYTYyMChhZHJlbm9fZ3B1KSkge1xuIgogICAgICAgICAiXHRcdFx0Z211"
    "X3dyaXRlKGdtdSwgMHg1MGYxLCAxKTtcbiIKICAgICAgICAgIlx0XHRcdGRldl9lcnIoZ211LT5kZXYsIFwiSzdHUFU6IHIxMzMg"
    "ZmFsPSUwOHggZmFsbmV4dD0lMDh4XFxuXCIsXG4iCiAgICAgICAgICJcdFx0XHRcdGdtdV9yZWFkKGdtdSwgUkVHX0E2WFhfR1BV"
    "X0dNVV9DWF9HTVVfQ1hfRkFMX0lOVEYpLCBnbXVfcmVhZChnbXUsIDB4NTBmMSkpO1xuIgogICAgICAgICAiXHRcdH1cblx0fVxu"
    "IikKCiAgICBlZGl0KHJvb3QsIGdtdSwKICAgICAgICAgIlx0Y2hpcGlkID0gYWRyZW5vX2dwdS0+cmV2LmNvcmUgPDwgMjQ7XG4i"
    "LAogICAgICAgICAiXHRnbXVfd3JpdGUoZ211LCBSRUdfQTZYWF9HTVVfQ00zX0NGRywgMHg0MDUyKTtcbiIKICAgICAgICAgIlx0"
    "Y2hpcGlkID0gYWRyZW5vX2dwdS0+cmV2LmNvcmUgPDwgMjQ7XG4iKQoKICAgIGVkaXQocm9vdCwgZ211LAogICAgICAgICAiXHRn"
    "bXVfd3JpdGUoZ211LCBSRUdfQTZYWF9HTVVfSEZJX1NGUl9BRERSLCBjaGlwaWQpO1xuIiwKICAgICAgICAgIlx0Z211X3dyaXRl"
    "KGdtdSwgUkVHX0E2WFhfR01VX0hGSV9TRlJfQUREUiwgY2hpcGlkKTtcbiIKICAgICAgICAgIlx0aWYgKGFkcmVub19pc19hNjIw"
    "KGFkcmVub19ncHUpKVxuIgogICAgICAgICAiXHRcdGRldl9lcnIoZ211LT5kZXYsIFwiSzdHUFU6IHIxMzMgY2hpcGlkPSUwOHgg"
    "c2ZyPSUwOHhcXG5cIixcbiIKICAgICAgICAgIlx0XHRcdGNoaXBpZCwgZ211X3JlYWQoZ211LCBSRUdfQTZYWF9HTVVfSEZJX1NG"
    "Ul9BRERSKSk7XG4iKQoKICAgIGVkaXQocm9vdCwgZ3B1LAogICAgICAgICAiXHRpZiAoKCFzdGF0ZSAmJiAhdmFsKSB8fCAoc3Rh"
    "dGUgJiYgKHZhbCA9PSBjbG9ja19jbnRsX29uKSkpXG5cdFx0cmV0dXJuO1xuIiwKICAgICAgICAgIlx0ZGV2X2VycigmZ3B1LT5w"
    "ZGV2LT5kZXYsIFwiSzdHUFU6IHIxMzMgaHdjZyBzdGF0ZT0lZCB2YWw9JTA4eCB3YW50PSUwOHggb3BzPSVkXFxuXCIsXG4iCiAg"
    "ICAgICAgICJcdFx0c3RhdGUsIHZhbCwgY2xvY2tfY250bF9vbiwgazdncHVfb3BzKTtcbiIKICAgICAgICAgIlx0aWYgKCEoYWRy"
    "ZW5vX2lzX2E2MjAoYWRyZW5vX2dwdSkgJiYgKGs3Z3B1X29wcyAmIDEyOCkpICYmXG4iCiAgICAgICAgICJcdCAgICAoKCFzdGF0"
    "ZSAmJiAhdmFsKSB8fCAoc3RhdGUgJiYgKHZhbCA9PSBjbG9ja19jbnRsX29uKSkpKVxuIgogICAgICAgICAiXHRcdHJldHVybjtc"
    "biIpCg=="
).decode()

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8", errors="surrogateescape").read()
call_anchor = "    k7_r132_gpufix(root)\n"
assert s.count(call_anchor) == 1, "r132 call anchor missing: %d" % s.count(call_anchor)
if "def k7_r133_gpufix(root):" not in s:
    end_anchor = 'if __name__ == "__main__":\n'
    assert s.count(end_anchor) == 1, "end anchor missing"
    s = s.replace(end_anchor, NEW_FUNC + "\n" + end_anchor, 1)
    print("a620_gpu_inject r133 function injected")
s = s.replace("    k7_r133_gpufix(root)\n", "")
s = s.replace(call_anchor, call_anchor + "    k7_r133_gpufix(root)\n", 1)
open(p, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("a620_gpu_inject r133 call order fixed")