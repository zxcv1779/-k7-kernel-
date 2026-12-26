# K7 GPU firmware (extracted from OPPO PCLM50 stock vendor image)

`k7-gpu-fw.tar.gz.b64` is the base64 encoding of a gzip-compressed tar archive
containing the GPU firmware files extracted from the OPPO K7 (PCLM50)
ColorOS 11/A12 vendor EROFS image (`/vendor/firmware`):

| file | size | sha256 |
|---|---:|---|
| a650_gmu.bin | 41548 | df79fa8482fcc7587bb239b9c9e2b24bce4729893b990fe3f82b30da8175b01c |
| a650_sqe.fw | 31632 | b4c27420fd6a5c6b511b254cc0fad8cdd40eea38ceb3418f895a1084f4460487 |
| a620_zap.b00 | 148 | ec9b9d5a67456384809624b14a00d15d36297e5f2e75728504cd872bc95e0947 |
| a620_zap.b01 | 6712 | a77df2e1bc16c590b1df50e486cfb31a1a8d5024a60b7f187d9fff9b4f8ecbfd |
| a620_zap.b02 | 1676 | 5a4de8ad881b57d64c3697b1078ce012fb47300d914a32c50522da762e2f2bd8 |
| a620_zap.mdt | 6860 | 301fd3c726097b4a2d18a9a38a6fe0f76ff5348f540237c58484cb18152fc469 |
| a620_zap.elf | 13964 | 59556ec50718f45793ad8062a68b0fc5f5e1ccaf255867be9dc5c9417e9d5ce1 |

The workflow prefers the base64 blob and verifies the tar.gz sha256
`3a0155b2baaa556c28b0f1f40eda96f8f581db477ccc7db083732f5442b8ef0d`.
If the blob is absent it falls back to downloading the same seven files
from the public CDN and verifies each file's sha256 before packing.
The files are installed into both `/lib/firmware/qcom/` and `/lib/firmware/`
inside the initramfs.  a650_sqe.fw in the stock ROM is ucode version 0x093,
so `patches/mainline/05-a650-sqe-v93.patch` relaxes the upstream 0x095 check.
