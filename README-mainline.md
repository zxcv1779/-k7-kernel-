# 主线 Linux 内核 on OPPO K7 (PCLM50 / SM7250)

主线内核云编 + 最小 initramfs + boot.img 打包链路，全部在 GitHub Actions 上跑。

## 文件说明

| 路径 | 作用 |
|---|---|
| `.github/workflows/kernel-mainline.yml` | 主流程（v5）：拉主线 master -> 打 SM7250 补丁 -> 注入 K7 dts -> 合入配置片段 -> 编 `Image` + `sm7250-oppo-pclm50.dtb` -> 做 initramfs -> mkbootimg 打 `boot.img` -> 上传 Artifacts |
| `k7-mainline.fragment` | K7 配置片段（关键驱动全部 =y：SM_GCC_7250、RPMHCC、RPMHPD、GDSC、GENI 串口、USB DWC3 gadget、QMP combo PHY、SNPS femto PHY、UFS 主机 + QMP UFS PHY、ext4/f2fs 等） |
| `dts/sm7250-oppo-pclm50.dts` | K7 板级 dts：model/compatible、uart2 @ 0x988000、USB0（dwc3 + HS/QMP PHY）、UFS（ufshc@1d84000 + QMP UFS PHY@1d87000） |
| `initramfs/init` | init：挂 proc/sys/devtmpfs，打印 UFS/USB probe 诊断，起 USB gadget（ttyGS0 + usb0），telnetd，ttyGS0/ttyMSM0 rescue shell |
| `scripts/split_mbox.py` | 把 patchew / lore 的 series mbox 解码 QP 后拆成单封补丁 |

## 板级支持清单（截至 2026-12-26，Run #13 验证通过）

| 硬件 | 状态 | 说明 |
|---|---|---|
| Debug UART (uart2@0x988000) | dts + 配置已加 | 主线 `qcom,geni-debug-uart`，cmdline `console=ttyMSM0` |
| USB0 device (gadget) | dts 节点已加 | wrapper 0x0a6f8800 `qcom,snps-dwc3`；dwc3 core 0x0a600000；HS PHY 0x88e3000 `qcom,usb-snps-hs-7nm-phy`；QMP combo PHY 0x88e8000 `qcom,sm8250-qmp-usb3-dp-phy`；`dr_mode="peripheral"` |
| UFS 存储 | dts 节点已加 | ufshc@1d84000（GIC_SPI 265，2 lanes）+ ufsphy@1d87000；驱动用 `qcom,sm8250-ufshc` / `qcom,sm8250-qmp-ufs-phy` |
| GCC / RPMHCC / RPMHPD / GDSC | 配置已开 | `SM_GCC_7250=y`、`QCOM_CLK_RPMH=y`、`QCOM_RPMHPD=y`、`QCOM_GDSC=y` |
| CPU (8 核) / GIC / PSCI / RPMH | 来自上游 sm7250.dtsi 补丁 #8 | — |
| PMIC / RPMH regulators | **未加** | sm7250.dtsi 无 PMIC 节点，PHY/USB 供电暂时拿 dummy regulator；真机上如果 UFS/USB 因缺电不通，下一步接入 pm6150/pm6150l + rpmh-regulators |
| TLMM pinctrl / SMMU / 显示 / 触屏 / 充电 | **未加** | 纯命令行 bring-up 不需要 |

## 补丁现状（2026-12-26，master a79543c10 实测）

SM7250 v18 系列（patchew 20261206-sm7250-v18）：1/2/3/6/7 已被主线吸收；**8 = `sm7250.dtsi`**（必需），5 = lmh SM7250 支持。

## 产物（Artifacts: `k7-mainline-master`）

- `boot.img` — header_v2，page 4096，base 0x00000000，kernel_offset 0x00008000，ramdisk_offset 0x01000000，tags 0x100，dtb 内嵌；cmdline: `earlycon=msm_geni_serial,0x988000 console=ttyMSM0,115200n8 loglevel=8 ignore_loglevel keep_bootcon`
- `Image`、`sm7250-oppo-pclm50.dtb`、`initramfs.cpio.gz`、`config.txt`、`System.map`、`build.log`

## K7 上测试（以后有空再做）

1. Actions 页进最新一次 run -> 下载 Artifact `k7-mainline-master` 解压，取 `boot.img`
2. 手机进 fastboot（电源+音量减），连电脑
3. **只临时启动，不要 flash**：`fastboot boot boot.img`（失败重启即回原系统）
4. 看电脑端（屏幕大概率是黑的）：
   - USB 串口（CDC ACM）：设备管理器出现 `COMx`；Linux `/dev/ttyACM0` → `picocom -b 115200 /dev/ttyACM0`，应看到 `K7 mainline initramfs` banner + probe 诊断
   - USB 网卡（ECM）：电脑配 `192.168.42.2/24`，`ping 192.168.42.1` 通后 `telnet 192.168.42.1` 进 shell

## 排错提示

- **banner 里先看三行诊断**：`/proc/partitions`（有 `sda` 表示 UFS 已枚举）、`UDC`（空 = dwc3 没 probe）、`probe 摘要`（dmesg 里 dwc3/phy/ufs 报错）
- **无任何内核日志**：earlycon 地址主线是 `0x988000`，官方 cmdline 用 `0x888000`
- **UDC 空 / usb0 不在**：先看 probe 摘要里 `phy-qcom-qmp-combo` / `phy-qcom-snps-femto-v2` / `dwc3-qcom` 是否 deferred（多半缺供电/PMIC）
- **缓存**：源码与 ccache 分开存；ccache 上限 2G，首次无命中属正常
