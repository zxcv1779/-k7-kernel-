# 主线 Linux 内核 on OPPO K7 (PCLM50 / SM7250-AB 765G)

云编目标：在 GitHub Actions 上产出可 `fastboot boot` 的 `boot.img`（主线内核 + 最小 Alpine initramfs），实机目标：**横屏 fbcon 命令行 + 触屏虚拟键盘 fbkbd**，串口/USB 网卡/SSH 保底。

## 当前方案（v9，2026-12-26）

内核源：`sm7250-mainline/linux_kernel`（master，基于 Linux 7.3，已含同 SoC 的 Redmi K30 5G picasso 显示/GPU bring-up）+ 运行时拉取 `lazybrar/avicii-mainline` 的 `10-touch.patch`（Goodix GT9886 触屏驱动，OnePlus Nord 同 SM7250 参考设计）。

- 面板：`samsung,ams644vk04`（1080x2400 DSC CMD AMOLED），`reset-gpios=<&pm8150l_gpios 3 GPIO_ACTIVE_LOW>`，`vddio=ts_vddio`（PM8150L gpio1 使能 L1C 1.8V）、`vdd=l2a 3.0V`、`vout=l3c 1.28V`；若实机是 1080x2340 的 S6E3FC2X01/AMS641RW01，把 compatible 改回 `samsung,s6e3fc2x01-ams641rw`
- 触屏：Goodix GT9886，I2C7 (`i2c@984000`, QUP1 SE1) gpio6/7 复用 qup11，0x5d，中断 gpio9 下降沿，reset gpio8 低有效，vdd=l2a 3.0V、vddio=ts_vddio
- 虚拟键盘 fbkbd：帧缓冲 5 行横屏键盘 + `/dev/uinput` 注入按键；cmdline 与 fbkbd 默认 `rotate 1`（横屏）

## 仓库文件

| 路径 | 作用 |
|---|---|
| `.github/workflows/kernel-mainline.yml` | v8：clone 内核 → 应用 patches + 拉取 avicii GT9886 触屏补丁 → 注入 K7 dts → 合 fragment(olddefconfig) → 编 Image+dtb → 编 fbkbd → 打 initramfs → mkbootimg header_v2 → artifact |
| `dts/sm7250-oppo-pclm50.dts` | K7 板级树：regulators + uart2 + UFS + USB + mdss/mdp/dsi0 + AMS644VK04 面板 + `&i2c7` GT9886 触屏 + ts_vddio + simplefb |
| `k7-mainline.fragment` | v9：GCC/DISPCC/GPUCC/PINCTRL/PDC/SPMI/DRM_MSM/PANEL S6E3FC2X01+AMS644VK04/LCDB/WLED/REFGEN/QFPROM/SMEM + VT+FBCON(ROTATION)+FONT_8x16+INPUT_UINPUT + I2C_QCOM_GENI/QCOM_GPI_DMA/TOUCHSCREEN_GOODIX_GT9886 + USB gadget acm/ecm + UFS |
| `initramfs/init` | 挂 fs → probe 诊断(partitions/UDC/DRM/fb/input) → USB gadget(acm+ecm)+telnetd → 有 `/dev/fb0` 时 tty1 横屏 shell + 后台 `fbkbd -r 1` → ttyGS0/ttyMSM0 rescue shell |
| `tools/fbkbd/fbkbd.c` + `scripts/gen_font.py` | 帧缓冲虚拟键盘；CI 从内核 `lib/fonts/font_8x16.c` 抽字模生成 `font8x16.h` |

## 已实现 / 待实机验证

| 项 | 状态 |
|---|---|
| UART debug console | `uart2@888000` + `earlycon=qcom_geni,0x888000 console=ttyMSM0,115200n8` |
| USB gadget acm(串口)/ecm(网卡) | 已编译，UDC 枚举 + ttyGS0 shell 早期已验证 |
| UFS | `ufshc@1d84000` + QMP PHY + dev-reset pinctrl |
| 显示 | AMS644VK04 + DPU 6.1 + DSI；供电路由按 OnePlus Nord 参考设计，实机未验证 |
| 横屏 fbcon | `console=tty1 fbcon=rotate:1`；方向相反时改 3 |
| 触屏 | 已接入 Goodix GT9886（驱动来自 avicii 补丁）；K7 实际触屏 IC 若不同需在 ColorOS 下 `cat /proc/bus/input/devices` 核实 |
| GPU / 固件 | 尚未启用 &gpu/&gmu（picasso 经验：fbdev 首开需 GPU 在位，需从原厂 `/vendor/firmware` 取 `a650_sqe.fw`/`a650_gmu.bin`/`a620_zap.*`） |

## 产物（Actions Artifact `k7-mainline-master`）

`boot.img`、`Image`、`sm7250-oppo-pclm50.dtb`、`initramfs.cpio.gz`、`fbkbd`、`config.txt`、`System.map`、`build.log`

cmdline：`earlycon=qcom_geni,0x888000 console=ttyMSM0,115200n8 console=tty1 fbcon=rotate:1 loglevel=8 ignore_loglevel keep_bootcon clk_ignore_unused pd_ignore_unused regulator_ignore_unused`

## 真机测试

1. 下载最新成功 run 的 Artifact → `boot.img`
2. `fastboot boot boot.img`（不刷写，失败重启即回原系统）
3. 串口 `picocom -b 115200 /dev/ttyACM0` 看 `--- DRM cards / fb ---` 与 probe 摘要
4. 屏幕亮 → tty1 显示横屏命令行，底部虚拟键盘点击输入
5. USB 网卡 `192.168.42.2/24` → `telnet 192.168.42.1`
