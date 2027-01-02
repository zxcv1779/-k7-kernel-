#!/usr/bin/env python3
"""r128: remove r127 bad GPUCC dump, add corrected GPUCC/PDC dumps + GDSC wait fix."""
import os, sys, zlib, base64

FUNC_B64 = "eNrtV21PIkkQ/s6vqGOjYXBwBlBgddnEQ8+97HkSxKwfSDpDdwMT5u16eoDE+N+vet4EHOQ8z8t9OI1Y3VVd/VTV09UN4xOYt4moNzpkGkQTe1URvi+1sxLgT7lc/t4GpTwDVMF1/77Xg+vLux4sLVviHHdYCEdAfSE4lZwlJkb/sgcscoPwGF3Erj7BjSXpDBbcY74wXMv2HNvjiTNpu7Y3PUsNew8geCi7DWPCl92OQZ05YXbY7UAlWQ1/UN/VcbqG0zWFpLawnG5HO089XD8A4xMrcmRY7KoBFcFdf8HBjwRwSzg2F9Aw8BdwVgibce049saZLeOc6FBmwkZlqNwYCoOBKaO0Frrtxql5TMt6vALS1IXSkjaFUIqISpiykALaE7oisdyFx9JIHitZ4MBc1c0W1dMpMlsSKoWTKE5PzFjBPaLCISpkgiHH2kamwhCLNGnMm6qOjgD/Y3A7e+BqpY8pyHR3hCZNMVluQGx/PUaz8w+XJFEFTOH4q8V5F/R8qzSxn+CCbR9gmHEnwAzDmE98wVWvoAGZWLZDlDo5IpZHZ77aN4O58G22bVpJsbuhqzoNVPFDh7VJgS1gHE0meBCrStZG3uPIS7pHhqK7lot8E7rhn/GFTTlU8b+OfckLJdCZhT6lNdVKKk3xQoI5cbkLVaqyZ2NsrhVUzFWTfTbxR8dEKQFbCq6wJ1D5iVINxZEUXEbCO0cZtyDYKyrxVtgpMXVncbeEgxDQ73QVF6R7YHZWOKCTaSLS9Xm6mi1zC1WsbCCwb6UWuahM5pm4CLmXWeTT1mycCKHDeeordN1o4Usej0aYUz0OBBOipxFZzKkg4KOUOZoOW3N1Uyu0bb20xdNfaIu0e+lXzRX6LbBtnRTbnhbYft7ht11kW4j3VFVfU2W2/chT5EACnJeeSqUt/gXsfQTE9RsMNMeNnIJ1c5ODaPsmEirfsp7RRNYtM5NYLlnNfC6TmvmKZr6ima9o5iua2YrUfie3FI4jqCgWtJvw5Qs0NG2XvpXp4aWuvXtttvgI6g2t2EXmY8OkGAVr79Fbu1Gy8R6UuHgfSvSxH2X9xEz1GzxVJImJmr29im5M7L4GE66BndewmOCeb1it1Uq1ZnVvpj1dzzvvUTqT3xWX6nZIbgXDmkjs2re3P6vbg9xdDdXzKnAsPAbIxDb4/hgC7OkSxo5P5+nLyncYUZq4qY+kUcUn4pxDGOE9I2f4NLy5hzk2sTAZ9e/B92A5sx0OSzTjEvAJGgVQNTD4xzhDaot5O3GahONGBC3VPpXDLMDaV5zWlX+CmEmKOc7h83k6jA0DHNa+bp+tOKL4FsNz2D1g2IyTcyACd5ZIiERsnYmRjKFlAwVNVfQFrsHVNbloPTwQBfCuP+wPLnqk/2NAer99J3fDi+H9nfYGJxidctRL/A36N99I//bH1SB2daW9DQ7+Nb7d3g3Jr78PB/jxy23CvaecbB4+eT6qqnEjVGnML/2XVQoEL6el/BeY0PmfCVtM2FceP5TP9Xm+PF+zfHpXJ0vbjJ4x8/m1K6HXV989uR/hd1l8qCJH9eTZu/WFFtufehGrm58/Ny+1JOO5up7nbfUm95Hah9DR4PFVFqXJzrgU+8LnvI83KVs/S+ubvJpZZZjk6/W8ZnalDwL9d2uknOl5yFrpTyf6IRk="
WRONG_B64 = "eNq9UstqwzAQvOcrFkOC3TqgpA+7Lc61h1566U0gXMkRIrYlJDsVlP57NwlOQyJDTpVA0g7D7M6uAA4rnsDJimin1hBvMml6po2DGeQJfNM2OqfRTlRbVlkbz5A7XxkM5ys80iAZd/SWvb5/PMO6VDVIz3RbTEWUnnPDybZaCWBM6aZq4GaTcQ4FKG2rpjQx8XfiaUEISYH4Jd7JS1DkYI3zMUfjnuBYvV0sM8Ds0kvhuC2mJPfATwPpeV02Zgjcl3XdQPvs3fD8wyltaTTats5Wpaj3dcMt+kOfPEnhAn1E9GqNB5KHNHbo9Rr3JFhHnoy0Hweg+3Y3sP0QwqSfAIpYAP3nj3qkJunkF59f2Ns="
FUNC = zlib.decompress(base64.b64decode(FUNC_B64)).decode("utf-8")
WRONG = zlib.decompress(base64.b64decode(WRONG_B64)).decode("utf-8")

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8", errors="surrogateescape").read()

bad = "ring->memptrs->wptr"
good = "(u32)(ring->next - ring->start)"
if bad in s:
    assert s.count(bad) == 1, s.count(bad)
    s = s.replace(bad, good)
    print("a620_gpu_inject r127 wptr fix applied")

badd = "a6xx_gmu_get_arc_level(&gpu->pdev->dev, gmu->gpu_freqs"
goodd = "a6xx_gmu_get_arc_level(&adreno_gpu->base.pdev->dev, gmu->gpu_freqs"
if badd in s:
    assert s.count(badd) == 1, s.count(badd)
    s = s.replace(badd, goodd)
    print("a620_gpu_inject r127 gmu arc device fix applied")

if WRONG in s:
    assert s.count(WRONG) == 1, "wrong r127 cc block count"
    s = s.replace(WRONG, "", 1)
    print("a620_gpu_inject r128 removed bad r127 GPUCC dump block")
else:
    print("a620_gpu_inject r128 bad r127 block already absent")

marker = "def k7_r128_gpufix(root):"
if marker not in s:
    call_anchor = "    k7_r127_diag(root)\n"
    assert s.count(call_anchor) == 1, "r127 call anchor missing"
    s = s.replace(call_anchor, call_anchor + "    k7_r128_gpufix(root)\n", 1)
    end_anchor = 'if __name__ == "__main__":\n'
    assert s.count(end_anchor) == 1, "end anchor missing"
    s = s.replace(end_anchor, FUNC + "\n" + end_anchor, 1)
    print("a620_gpu_inject r128 patches injected")
else:
    print("a620_gpu_inject r128 already present")

open(p, "w", encoding="utf-8", errors="surrogateescape").write(s)
