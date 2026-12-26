# GPU 固件（可选，用于点亮 fbdev 末端合成）

主线 msm DRM 在 SM7250 上需要 Adreno 620 的固件才能完全 probe（sm7250-mainline 经验：无 GPU 在位时 fbdev 首次打开可能静默挂死）。

从 ColorOS（已 root，或线刷包提取）拉取后放到本目录，下一次 CI 会自动打进 initramfs `/lib/firmware/qcom/sm7250/`：

```bash
adb shell su -c 'ls -l /vendor/firmware/ | grep -E "a650|a620"'
adb pull /vendor/firmware/a650_sqe.fw firmware/
adb pull /vendor/firmware/a650_gmu.bin firmware/
# ZAP shader 可能是 a620_zap.mbn / a620_zap.b* 系列，全部拉下来
adb pull /vendor/firmware/a620_zap.mbn firmware/ 2>/dev/null
```

文件名对应 dts 中 GPU 节点期望的 `qcom/sm7250/...` 路径；未放固件时 CI 仍可产出内核，但 &gpu/&gmu 保持 disabled。
