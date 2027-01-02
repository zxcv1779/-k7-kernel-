import os, base64
NEW_FUNC = base64.b64decode("ZGVmIGs3X3IxMzVfZ3B1Zml4KHJvb3QpOgogICAgIyBLNyByMTM1OiBlbmFibGUgUERDIDR0aCBUQ1MgY29tbWFuZCBzbG90ICh2cm0uc29jKSB2aWEgQ01EX0VOQUJMRV9CQU5LIGJpdDMuCiAgICBnbXUgPSAiZHJpdmVycy9ncHUvZHJtL21zbS9hZHJlbm8vYTZ4eF9nbXUuYyIKICAgIGNvbmQgPSAiKHZybV9yZXNvdXJjZV9hZGRyICYmIGFkcmVub19pc19hNjIwKGFkcmVub19ncHUpKSA/IDB4ZiA6IDciCgogICAgZWRpdChyb290LCBnbXUsCiAgICAgICAgICJcdHBkY193cml0ZShwZGNwdHIsIFJFR19BNlhYX1BEQ19HUFVfVENTMV9DTURfRU5BQkxFX0JBTkssIDcpO1xuIiwKICAgICAgICAgIlx0cGRjX3dyaXRlKHBkY3B0ciwgUkVHX0E2WFhfUERDX0dQVV9UQ1MxX0NNRF9FTkFCTEVfQkFOSywgIiArIGNvbmQgKyAiKTtcbiIpCgogICAgZWRpdChyb290LCBnbXUsCiAgICAgICAgICJcdHBkY193cml0ZShwZGNwdHIsIFJFR19BNlhYX1BEQ19HUFVfVENTM19DTURfRU5BQkxFX0JBTkssIDcpO1xuIgogICAgICAgICAiXHRwZGNfd3JpdGUocGRjcHRyLCBSRUdfQTZYWF9QRENfR1BVX1RDUzNfQ01EX1dBSVRfRk9SX0NNUExfQkFOSywgMCk7XG4iLAogICAgICAgICAiXHRwZGNfd3JpdGUocGRjcHRyLCBSRUdfQTZYWF9QRENfR1BVX1RDUzNfQ01EX0VOQUJMRV9CQU5LLCAiICsgY29uZCArICIpO1xuIgogICAgICAgICAiXHRwZGNfd3JpdGUocGRjcHRyLCBSRUdfQTZYWF9QRENfR1BVX1RDUzNfQ01EX1dBSVRfRk9SX0NNUExfQkFOSywgMCk7XG4iCiAgICAgICAgICJcdGlmIChhZHJlbm9faXNfYTYyMChhZHJlbm9fZ3B1KSlcbiIKICAgICAgICAgIlx0XHRkZXZfZXJyKGdtdS0+ZGV2LCBcIks3R1BVOiByMTM1IHBkYyBiYW5rIHQxPSUwOHggdDM9JTA4eCB2cm09JXhcXG5cIixcbiIKICAgICAgICAgIlx0XHRcdHJlYWRsKHBkY3B0ciArIChSRUdfQTZYWF9QRENfR1BVX1RDUzFfQ01EX0VOQUJMRV9CQU5LIDw8IDIpKSxcbiIKICAgICAgICAgIlx0XHRcdHJlYWRsKHBkY3B0ciArIChSRUdfQTZYWF9QRENfR1BVX1RDUzNfQ01EX0VOQUJMRV9CQU5LIDw8IDIpKSxcbiIKICAgICAgICAgIlx0XHRcdHZybV9yZXNvdXJjZV9hZGRyKTtcbiIpCg==").decode()
p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8", errors="surrogateescape").read()
marker = "def k7_r135_gpufix(root):"
if marker in s:
    i = s.index(marker)
    j = s.index("\nif __name__", i)
    s = s[:i] + NEW_FUNC + "\n" + s[j:]
    print("a620_gpu_inject r135 function replaced")
else:
    end_anchor = 'if __name__ == "__main__":\n'
    assert s.count(end_anchor) == 1
    s = s.replace(end_anchor, NEW_FUNC + "\n" + end_anchor, 1)
    print("a620_gpu_inject r135 function injected")
call_anchor = "    k7_r134_gpufix(root)\n"
assert s.count(call_anchor) == 1, "r134 call anchor missing"
s = s.replace("    k7_r135_gpufix(root)\n", "")
s = s.replace(call_anchor, call_anchor + "    k7_r135_gpufix(root)\n", 1)
open(p, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("a620_gpu_inject r135 done")