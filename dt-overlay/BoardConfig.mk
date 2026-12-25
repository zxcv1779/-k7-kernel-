#
# Skyward-Recovery · OPPO K7 / PCLM50 (SM7250 · lito)
# 基础：TWRP 12.1 minimal manifest
#
# 下面所有分区尺寸、内核、cmdline 都是从国行 ColorOS 11 固件
#   PCLM50domestic_11_F.11_2023090812170000 / extract
# 里实测解析出来的（scripts/parse_firmware.py），不是抄别家机型的值。
#

DEVICE_PATH := device/oppo/PCLM50

ALLOW_MISSING_DEPENDENCIES                      := true
BUILD_BROKEN_DUP_RULES                          := true
BUILD_BROKEN_ELF_PREBUILT_PRODUCT_COPY_FILES    := true
BUILD_BROKEN_PLUGIN_VALIDATION                  := soong-libaosprecovery_defaults soong-libguitwrp_defaults soong-libminuitwrp_defaults soong-vold_defaults

# ---------------------------------------------------------------- 架构
TARGET_ARCH                 := arm64
TARGET_ARCH_VARIANT         := armv8-2a
TARGET_CPU_ABI              := arm64-v8a
TARGET_CPU_VARIANT          := cortex-a76
TARGET_CPU_VARIANT_RUNTIME  := cortex-a76

TARGET_2ND_ARCH                 := arm
TARGET_2ND_ARCH_VARIANT         := armv8-2a
TARGET_2ND_CPU_ABI              := armeabi-v7a
TARGET_2ND_CPU_ABI2             := armeabi
TARGET_2ND_CPU_VARIANT          := cortex-a55
TARGET_2ND_CPU_VARIANT_RUNTIME  := cortex-a55

TARGET_BOARD_PLATFORM           := lito
TARGET_BOOTLOADER_BOARD_NAME    := lito
QCOM_BOARD_PLATFORMS            += lito

# ---------------------------------------------------------------- 内核（固件实测）
# 直接从官方 boot.img 抠出来的 arm64 Image（未压缩；单独的多段 dtb 见下面 --dtb 段）：
#   build/fw/boot/kernel → prebuilt/Image
# 实测：header_v2, page=4096, kernel=41889808 字节, 0x38 处为 "ARMd"
TARGET_PREBUILT_KERNEL      := $(DEVICE_PATH)/prebuilt/Image
BOARD_KERNEL_IMAGE_NAME     := Image
BOARD_KERNEL_BASE           := 0x00000000
BOARD_KERNEL_PAGESIZE       := 4096
BOARD_KERNEL_OFFSET         := 0x00008000
BOARD_RAMDISK_OFFSET        := 0x01000000
BOARD_KERNEL_TAGS_OFFSET    := 0x00000100
BOARD_MKBOOTIMG_ARGS        += --header_version 2
BOARD_MKBOOTIMG_ARGS        += --pagesize $(BOARD_KERNEL_PAGESIZE)

# 官方 boot.img / recovery.img 的 header_v2 里都带一个独立 dtb 段（#66 实测数据）：
#   dtb_size = 10552865 字节，文件内偏移 42,913,792（= 4096 + pad(kernel) + pad(ramdisk)）
#   起手 d00dfeed、内含 27 段 FDT，dtb_addr = 0x01F00000
# 少了它 mkbootimg 直接拒绝出图：
#   ValueError: DTB image must not be empty.
# dtb.img 由官方 boot.img 原样抠出（不是 dtbo.img，dtbo 仍是独立分区）。
BOARD_MKBOOTIMG_ARGS        += --dtb $(DEVICE_PATH)/dtb.img
BOARD_MKBOOTIMG_ARGS        += --dtb_offset 0x01f00000

# 官方 boot.img 的 cmdline（少一项都可能卡第一屏或触摸/串口异常）
BOARD_KERNEL_CMDLINE := console=ttyMSM0,115200,n8 earlycon=msm_geni_serial,0x888000 \
    androidboot.hardware=qcom androidboot.console=ttyMSM0 androidboot.memcg=1 \
    lpm_levels.sleep_disabled=1 video=vfb:640x400,bpp=32,memsize=3072000 \
    msm_rtb.filter=0x237 service_locator.enable=1 androidboot.usbcontroller=a600000.dwc3 \
    swiotlb=2048 cgroup.memory=nokmem,nosocket loop.max_part=7 kpti=off buildvariant=user

# dtbo 是独立分区（dtbo.img 24 MiB），不打进 boot/recovery。
# 关键：这两个变量【一个都不能定义】，连 := false 都不行——AOSP 的 Makefile 用的是
#   ifneq ($(BOARD_INCLUDE_RECOVERY_DTBO),)   ← 判"非空"，写 false 也算定义了，
# 于是 mkbootimg 会收到空的 --recovery_dtbo，报
#   mkbootimg: error: argument --recovery_dtbo: expected one argument
# 完全不定义 → 默认按 dtbo 独立分区处理，recovery.img 不带 dtbo 段，设备 dtbo 分区保持官方原样。
# BOARD_KERNEL_SEPARATED_DTBO := true
# BOARD_INCLUDE_RECOVERY_DTBO := false

# ---------------------------------------------------------------- 分区（固件实测）
BOARD_BOOTIMAGE_PARTITION_SIZE       := 0x6000000   # 96 MiB  (lun4 boot / bootbak)
BOARD_RECOVERYIMAGE_PARTITION_SIZE   := 0x6000000   # 96 MiB  (lun4 recovery / recoverybak)
BOARD_DTBOIMG_PARTITION_SIZE         := 0x1800000   # 24 MiB  (lun4 dtbo / dtbobak)
BOARD_METADATAIMAGE_PARTITION_SIZE   := 0x1000000   # 16 MiB  (lun0 metadata)

BOARD_SUPER_PARTITION_SIZE           := 0x200800000 # 8200 MiB (lun0 super, 2099200×4096)
BOARD_SUPER_PARTITION_GROUPS         := qti_dynamic_partitions
BOARD_QTI_DYNAMIC_PARTITIONS_SIZE    := 0x200700000 # super - 1 MiB
# 逻辑分区名取自官方 recovery.fstab（本机实测只有这 6 个，没有 system_ext）
BOARD_QTI_DYNAMIC_PARTITIONS_PARTITION_LIST := \
    system vendor product odm my_product my_engineering

TARGET_COPY_OUT_VENDOR      := vendor
TARGET_COPY_OUT_ODM         := odm
TARGET_COPY_OUT_PRODUCT     := product
TARGET_COPY_OUT_SYSTEM_EXT  := system_ext

# board_config.mk 强制要求：TARGET_COPY_OUT_* 不是默认值时，
# 每个对应分区都必须声明文件系统类型，否则 lunch 直接报 616 行错误
BOARD_SYSTEMIMAGE_FILE_SYSTEM_TYPE      := ext4
BOARD_VENDORIMAGE_FILE_SYSTEM_TYPE      := ext4
BOARD_PRODUCTIMAGE_FILE_SYSTEM_TYPE     := ext4
BOARD_ODMIMAGE_FILE_SYSTEM_TYPE         := ext4
BOARD_SYSTEM_EXTIMAGE_FILE_SYSTEM_TYPE  := ext4
BOARD_USES_METADATA_PARTITION           := true

# 官方 recovery.fstab 实测：system/vendor/product 为 ext4 + erofs 双类型，
# userdata 为 f2fs + fileencryption=ice + wrappedkey + metadata keydirectory
BOARD_USES_METADATA_PARTITION        := true
BOARD_USES_SYSTEM_AS_ROOT            := true
TARGET_USERIMAGES_USE_EXT4           := true
TARGET_USERIMAGES_USE_F2FS           := true
TARGET_USES_MKE2FS                   := true
# AVB 关掉：这是 non-A/B 设备，BOARD_AVB_ENABLE:=true 时 Makefile 会强制要求
# BOARD_AVB_RECOVERY_KEY_PATH / _ALGORITHM，而 K7 BL 已解锁、走 fastboot 直接刷，
# 不需要 vbmeta 签名链（否则还会要求 system/vendor 各分区的 AVB key）
BOARD_AVB_ENABLE                     := false
BOARD_PROPERTY_OVERRIDES_SPLIT_ENABLED := true

# ---------------------------------------------------------------- Recovery 基础
TARGET_RECOVERY_PIXEL_FORMAT    := RGBX_8888
TARGET_RECOVERY_FSTAB           := $(DEVICE_PATH)/recovery.fstab
TARGET_RECOVERY_QCOM_RTC_FIX    := true
RECOVERY_SDCARD_ON_DATA         := true
TW_INCLUDE_FASTBOOTD            := true          # fastbootd 刷 super 内逻辑分区
TW_USE_DMCTL                    := true
TW_SKIP_ADDITIONAL_FSTAB        := true
TW_EXCLUDE_APEX                 := true
TW_EXCLUDE_DEFAULT_USB_INIT     := true
TW_USE_TOOLBOX                  := true
TW_USE_SERIALNO_PROPERTY_FOR_DEVICE_ID := true

# ---------------------------------------------------------------- 解密（FBE + metadata）
# 2026-12-25 实测结论（真机取证的硬证据）：
#   1) TWRP 12.1 分支的 vold 解密层只实现 AIDL android.hardware.security.keymint，
#      /system/bin/recovery 里 "IKeymasterDevice"（HIDL 4.0）引用数 = 0，
#      NEEDED 里也没有 android.hardware.keymaster@4.0.so。
#   2) ColorOS 11 只提供 HIDL keymaster@4.0-service-qti。
#   3) 于是解密链在 fscrypt_unlock_user_key 处必然 fail（日志实证）。
#   ⇒ 必须用 twrp-11.0 分支编译，其 vold 的 Keymaster 为 HIDL 实现，与真机同代。
# 真机加密事实（已实测）：
#   /data = sda10 f2fs，mode = "ice:aes-256-cts:v1+wrappedkey_v0"
#   keydirectory = /data/unencrypted/key（keymaster_key_blob 463 B 在位）
#   /metadata = sda7，**明文 ext4 可直挂**（无 metadata encryption，不能标 wrappedkey）
TW_INCLUDE_CRYPTO               := true
TW_INCLUDE_CRYPTO_FBE           := true
TW_INCLUDE_OMAPI                := true
TW_INCLUDE_FBE_METADATA_DECRYPT := true
TW_PREPARE_DATA_MEDIA_EARLY     := true

# ---------------------------------------------------------------- 文件系统工具
TW_ENABLE_ALL_PARTITION_TOOLS   := true
TW_INCLUDE_REPACKTOOLS          := true
TW_INCLUDE_RESETPROP            := true
TW_INCLUDE_7ZA                  := true
TW_INCLUDE_ZSTD                 := true
TW_INCLUDE_NTFS_3G              := true
TW_INCLUDE_FUSE_EXFAT           := true
TW_INCLUDE_FUSE_NTFS            := true
TW_ENABLE_FS_COMPRESSION        := true
TW_INCLUDE_SQLITE3              := true
# system/vendor 是 erofs：靠内核 CONFIG_EROFS_FS 挂载，TWRP 侧只需能 read，
# 若要备份成镜像再打包，打开下面这行（twrp-12.1 已带 erofs-utils）
# TW_INCLUDE_EROFS              := true

# ---------------------------------------------------------------- 显示 / 输入
TW_THEME                        := portrait_hdpi
TW_ROTATION                     := 0
TW_BRIGHTNESS_PATH              := /sys/class/backlight/panel0-backlight/brightness
TW_MAX_BRIGHTNESS               := 2047
TW_DEFAULT_BRIGHTNESS           := 1024
TW_FRAMERATE                    := 60
# 触摸失效根因（实测定位）：任何一次 screen blank 都会让触摸屏在内核态
# tp_suspend，而 msm drm 唤醒时不再发 fb blank=0，tp_resume 永不触发（resume=0）。
# 因此三个 flag 全部关掉：启动不 blank、屏保不 blank、屏幕永不超时息屏。
TW_SCREEN_BLANK_ON_BOOT         := false
TW_NO_SCREEN_BLANK              := true
TW_NO_SCREEN_TIMEOUT            := true
TW_EXTRA_LANGUAGES              := true
TW_CUSTOM_CPU_TEMP_PATH         := "/sys/class/thermal/thermal_zone0/temp"
TW_SUPPORT_INPUT_AIDL_HAPTICS   := false

# ---------------------------------------------------------------- Wi-Fi（关键扩展）
# 千万不要设 TW_NO_NETWORK，否则 TWRP 编译期就把网络相关代码裁掉，WLAN 页直接消失。
# SM7250 走 CNSS：先按顺序 insmod vendor 模块，wpa_supplicant 才有 wlan0。
# 模块名以真机 /vendor/lib/modules 为准（scripts/pull_vendor_blobs.ps1 会列出来）
TW_LOAD_VENDOR_MODULES := "qca_cld3_wlan.ko cnss2.ko cnss_utils.ko cnss_prealloc.ko cnss_nl.ko cnss_plat_ipc_qmi_svc.ko wlan_firmware_service.ko cfg80211.ko mac80211.ko rfkill.ko"
TW_LOAD_VENDOR_MODULES_EXCLUDE_GKI := true
TW_INCLUDE_WIFI_UTILS           := true

# ---------------------------------------------------------------- 其它
TW_DEVICE_VERSION               := SKYWARD-1.0
PLATFORM_VERSION                := 99.87.36
PLATFORM_VERSION_LAST_STABLE    := $(PLATFORM_VERSION)
PLATFORM_SECURITY_PATCH         := 2099-12-31
VENDOR_SECURITY_PATCH           := $(PLATFORM_SECURITY_PATCH)
TARGET_USES_LOGD                := true
TWRP_INCLUDE_LOGCAT             := true
TARGET_RECOVERY_DEVICE_MODULES  += debuggerd
TARGET_RECOVERY_DEVICE_MODULES  += strace
