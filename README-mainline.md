# 主线 Linux 内核 on OPPO K7 (PCLM50 / SM7250)

主线内核云编 + 最小 initramfs + boot.img 打包链路，全部在 GitHub Actions 上跑。

## 文件说明

| 路径 | 作用 |
|---|---|
| `.github/workflows/kernel-mainline.yml` | 主流程（v5）：拉主线 master -> 打 SM7250 补丁 -> 注入 K7 dts -> 合入配置片段 -> 编 `Image` + `sm7250-oppo-pclm50.dtb` -> 做 initramfs -> mkbootimg 打 `boot.img` -> 上传 Artifacts |
| `k7-mainline.fragment` | K7 配置片段（GENI 串口、USB DWC3 gadget ACM/ECM/RNDIS、DEVTMPFS 等），CI 用 `scripts/config` 并入 arm64 `defconfig` |
| `dts/sm7250-oppo-pclm50.dts` | K7 板级 dts：model/compatible、`stdout-path = serial0`（uart2 @ 0x988000）、memory（bootloader 填 size），以及 **USB0 节点**（dwc3 wrapper 0x0a6f8800 + dwc3 core 0x0a600000 + HS femto PHY 0x88e3000 + QMP combo PHY 0x88e8000，地址/中断/时钟取自 OPPO 下游 4.19 `lito-usb.dtsi` 19015） |
| `initramfs/init` | initramfs 的 init：挂 proc/sys/devtmpfs，起 USB gadget（ttyGS0 串口 + usb0 网卡），起 busybox `telnetd`，ttyGS0 上开 shell |
| `scripts/split_mbox.py` | 把 patchew / lore 的 series mbox 解码 QP 后拆成单封补丁（`git apply` 逐个尝试，已合入主线的自动跳过） |

## 补丁现状（2026-12-26，master a79543c10 实测）

SM7250 v18 系列（patchew 20261206-sm7250-v18）：
- 1/2/3/6/7 已被主线吸收（`gcc-sm7250.c`、`gpucc-sm7250.c`、`qcom,sm7250-gcc.h`、scm/display bindings 都在树里）
- **8 = `arch/arm64/boot/dts/qcom/sm7250.dtsi`**（必需）
- 5 = lmh SM7250 支持（贴在主线已重构的 `lmh.c` 上）

## 产物（Artifacts: `k7-mainline-master`）

- `boot.img` — header_v2，page 4096，base 0x00000000，kernel_offset 0x00008000，ramdisk_offset 0x01000000，tags 0x100，dtb 内嵌；cmdline: `earlycon=msm_geni_serial,0x988000 console=ttyMSM0,115200n8 loglevel=8 ignore_loglevel keep_bootcon`
- `Image` — 主线 arm64 内核
- `sm7250-oppo-pclm50.dtb` — K7 dtb（含 USB 节点）
- `initramfs.cpio.gz` — Alpine 3.25.1 minirootfs + init
- `config.txt` / `System.map` / `build.log`

## v5 变更

- 构建目录改为 `$GITHUB_WORKSPACE/kout`（移出源码树），源码缓存不再夹带 out/，解决 `Cache save failed`
- 新增 ccache（`CC="ccache aarch64-linux-gnu-gcc"`，上限 2G），二次编译走缓存提速
- K7 dts 新增 USB0 三节点：
  - `usb_1_hsphy` phy@88e3000 → `qcom,usb-snps-hs-7nm-phy`
  - `usb_1_qmpphy` phy@88e8000 → `qcom,sm8250-qmp-usb3-dp-phy`
  - `usb_1` usb@a6f8800 → `qcom,sm7250-dwc3`, `qcom,snps-dwc3`（主线 dwc3-qcom 驱动只认通用 `qcom,snps-dwc3`），子节点 `usb@a600000` → `snps,dwc3`，`dr_mode = "peripheral"`

## K7 上测试

1. Actions 页进最新一次 run -> 下载 Artifact `k7-mainline-master` 解压，取 `boot.img`
2. 手机进 fastboot（电源+音量减），连电脑
3. **只临时启动，不要 flash**：
   ```
   fastboot boot boot.img
   ```
   失败重启即回原系统（boot/recovery 分区不动）。
4. 看电脑端（屏幕大概率是黑的）：
   - USB 串口（CDC ACM）：设备管理器出现 `COMx`；Linux 下 `/dev/ttyACM0` → `picocom -b 115200 /dev/ttyACM0`，应看到 `K7 mainline initramfs` 横幅 + 内核日志
   - USB 网卡（ECM）：电脑配 `192.168.42.2/24`，`ping 192.168.42.1` 通后 `telnet 192.168.42.1` 进 shell

## 排错提示

- **既无串口也无网卡**：看 build.log 里 `usb@a6f8800`/`phy@88e3000`/`phy@88e8000` 是否 probe 失败；HS PHY 驱动 `phy-qcom-snps-femto-v2` 需要 `vdda-pll/vdda33/vdda18` 供电（sm7250.dtsi 无 PMIC 节点，会拿 dummy 稳压器），QMP combo 同理
- **无任何内核日志**：主线 geni 串口与官方 boot 的 earlycon 地址不同（dts uart2 是 `0x988000`，官方 cmdline 用 `0x888000`）
- **缓存**：源码与 ccache 分开存；ccache 上限 2G，首次无命中属正常
