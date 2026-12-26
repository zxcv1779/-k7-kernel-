# GPU 固件（可选，用于点亮 fbdev 末端合成）

主线 msm DRM 在 SM7250 上需要 Adreno 620 的固件才能完整 probe（sm7250-mainline 经验：缺 zap 会导致 GPU probe 失败，无 GPU 时 fbdev 首次打开可能静默挂死）。

固件名必须与内核 catalog 写死的名字逐字一致（已在 `drivers/gpu/drm/msm/adreno/a6xx_catalog.c` A620 条目核对）：

- `a650_sqe.fw`
- `a650_gmu.bin`
- `a620_zap.mdt` + 分段 `a620_zap.b00` / `a620_zap.b01` / `a620_zap.b02`

从 ColorOS（已 root，或线刷包提取）拉取后放到本目录（可带子目录 `qcom/`），下一次 CI 会自动打进 initramfs `/lib/firmware/qcom/` 和 `/lib/firmware/` 双路径：

```bash
adb shell su -c 'ls -l /vendor/firmware/ | grep -E "a650|a620"'
mkdir -p firmware
adb pull /vendor/firmware/a650_sqe.fw firmware/
adb pull /vendor/firmware/a650_gmu.bin firmware/
for f in a620_zap.mdt a620_zap.b00 a620_zap.b01 a620_zap.b02; do adb pull /vendor/firmware/$f firmware/; done
```

未放固件时 CI 仍可产出内核（`&gpu`/`&gmu` 保持 disabled），显示走 DPU/DSI + panel 驱动；放了固件并开启 `&gpu`/`&gmu` 后再进一步验证 fbdev/GPU。
