# 主线 Linux 内核 on OPPO K7 (PCLM50 / SM7250-AB 765G)

云编目标：在 GitHub Actions 上产出可 `fastboot boot` 的 `boot.img`（主线内核 + 最小 Alpine initramfs），实机目标：**横屏 fbcon 命令行 + 触屏虚拟键盘 fbkbd**，串口/USB 网卡/SSH 保底。

## 当前方案（v7，2026-12-26）

内核源从 `torvalds/linux` + patchew mbox 补丁，**切换为 `sm7250-mainline/linux_kernel`（master，基于 Linux 7.3）**。该树已包含同 SoC（lito/SM7250）Xiaomi Redmi K30 5G (picasso) 的完整主线 bring-up：

- `drivers/clk/qcom/dispcc-sm7250.c`（45 时钟 + MDSS GDSC + LUCID PLL）、`gcc-sm7250.c` 全量偏移审计、`gpucc-sm7250.c`
- `drivers/pinctrl/qcom/pinctrl-sm7250.c`（146 脚 + no_get_direction）
- `drivers/gpu/drm/msm` DPU 6.1 catalog `dpu_6_1_sm7250.h`、DSI v2.4 显式 reparent、PM8150L LCDB 调节器驱动、ubwc 表、watchdog 停狗
- `arch/arm64/boot/dts/qcom/sm7250.dtsi`（带 mdss/mdp/dsi0/dsi0_phy/dispcc/tlmm/geniqup/ufs/usb/gpu 等节点）

参考文档：https://github.com/sm7250-mainline/docs （display-bringup.md / touch-bringup.md / porting-filelist.md）

## 仓库文件

| 路径 | 作用 |
|---|---|
| `.github/workflows/kernel-mainline.yml` | v7：clone `sm7250-mainline/linux_kernel` – 注入 K7 dts → 合 fragment → `make -k O=kout Image qcom/sm7250-oppo-pclm50.dtb` → 编译 `fbkbd` → 打 initramfs → mkbootimg header_v2 → artifact |
| `dts/sm7250-oppo-pclm50.dts` | K7 板级树：regulators（PM8150/PM8150L rpmh-regulators）+ uart2 + UFS + USB(qusb HS PHY) + mdss/mdp/dsi0 + **AMS641RW01 面板**（`samsung,s6e3fc2x01-ams641rw`，vddio/vci/poc + reset-gpio=pm8150l gpio3）+ simplefb stolen-fb |
| `k7-mainline.fragment` | v8：`SM_GCC_7250/SM_DISPCC_7250/PINCTRL_SM7250/QCOM_PDC/SPMI/PINCTRL_QCOM_SPMI_PMIC/SM_DISPCC_7250/DRM_MSM/DRM_PANEL_SAMSUNG_S6E3FC2X01/REGULATOR_QCOM_LCDB/WLED/REFGEN/NVMEM_QCOM_QFPROM/QCOM_SMEM` + `VT/FRAMEBUFFER_CONSOLE(_ROTATION)/FONT_8x16/INPUT_UINPUT` + USB gadget acm/ecm + UFS |
| `initramfs/init` | 挂基础 fs → probe 诊断（partitions/UDC/DRM/fb/input）→ USB gadget(acm+ecm)+telnetd → 有 `/dev/fb0` 时：`tty1` 开 fbcon 横屏 shell 并在后台起 `/usr/bin/fbkbd -r 1`；无 fb0 则跳过 → ttyGS0/ttyMSM0 rescue shell |
| `tools/fbkbd/fbkbd.c` + `scripts/gen_font.py` | 帧缓冲虚拟键盘（mmap `/dev/fb0` 画 5 行横屏键盘，读 `/dev/input/eventX`，`/dev/uinput` 注入 EV_KEY 给 VT）；CI 从内核 `lib/fonts/font_8x16.c` 抽 4096 字节生成 `font8x16.h`，静态交叉编译进 initramfs `/usr/bin/fbkbd` |
| `scripts/split_mbox.py` | （历史）patchew mbox 拆分；v7 起不再主链使用 |

## 已实现 / 待实机验证

| 项 | 状态 |
|---|---|
| UART debug console | dts `uart2@888000` + cmdline `earlycon=qcom_geni,0x888000 console=ttyMSM0,115200n8`（早期 v5 的 0x988000 已纠正为官方值 0x888000） |
| USB gadget acm(串口)/ecm(网卡) | dts + config；早期 run 已验证 UDC 枚举 + ttyGS0 shell；v7 改用 qusb HS PHY + regulator 链 |
| UFS | dts + config（`ufshc@1d84000` + QMP UFS PHY）；v7 加 dev-reset pinctrl + vcc/vccq2 供电 |
| 显示（DPU 6.1 + DSI + AMS641RW01） | dts + 全套驱动已编译；**未点亮**：面板 vci/poc 供电路由是按下游 lito 参考表推的（vddio=l1c 1.8V，vci=l2a 3.0V，poc=l7a 1.8V），若黑屏看 dmesg panel/dsi 报错调 phandle |
| 横屏 fbcon | cmdline `console=tty1 fbcon=rotate:1`；fbkbd 默认 `-r 1`；方向相反则两处都改 3 |
| 触屏 | **未完成**：K7 触屏 IC/总线尚未查实（上游驱动候选 goodix/novatek-nvt-ts/himax；picasso 是 Novatek NT36672C TDDI SPI，K7 为 Samsung AMS641RW01 面板，可能为 Synaptics TCM oncell 或独立 I2C IC）。需在 ColorOS/adb 下跑 `cat /proc/bus/input/devices`、`getevent -pl`、`ls /sys/bus/i2c/devices/*/name` 确认真实器件后补 dt 节点 |
| GPU / 固件 | 未启用（picasso 报告 fbdev 首开需 GPU 在位；待补 `a650_sqe.fw`/`a650_gmu.bin`/`a620_zap.*` 到 initramfs 并开 &gpu/&gmu） |

## 产物（Actions Artifact `k7-mainline-master`）

`boot.img`（header_v2, pagesize 4096, base 0, kernel_offset 0x8000, ramdisk_offset 0x01000000, tags 0x100, dtb 内嵌）、`Image`、`sm7250-oppo-pclm50.dtb`、`initramfs.cpio.gz`、`fbkbd`、`config.txt`、`System.map`、`build.log`

cmdline（v7）：`earlycon=qcom_geni,0x888000 console=ttyMSM0,115200n8 console=tty1 fbcon=rotate:1 loglevel=8 ignore_loglevel keep_bootcon clk_ignore_unused pd_ignore_unused regulator_ignore_unused`

## 真机测试

1. 下载最新成功 run 的 Artifact → `boot.img`
2. `fastboot boot boot.img`（不刷写，失败重启即回原系统）
3. 串口 `picocom -b 115200 /dev/ttyACM0` 看 banner 中 `--- DRM cards / fb ---` 与 probe 摘要
4. 屏幕亮 → tty1 直接显示命令行，底部虚拟键盘点击输入；亮但颜色不对/方向不对 → 见上表调 format/rotate
5. USB 网卡 `192.168.42.2/24` → `telnet 192.168.42.1`

## 排错提示

- 无日志：earlycon 用 `qcom_geni,0x888000`（不是 0x988000）
- `DRM cards / fb` 为空：dmesg grep `dispcc|mdss|dsi|panel|regulator`；`-517`=supplier 未就绪，`-131`=regulator 电压/类型超界，`-22`=参数，`-16`=时钟 stuck
- 显示不亮但 `card0` 在：先看 &gpu/&gmu 是否需启用（GPU 固件）
- 模块加载失败：initramfs 无模块，fragment 里驱动必须 `=y`
