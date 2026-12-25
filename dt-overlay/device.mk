#
# Skyward-Recovery device.mk  ·  OPPO K7 / PCLM50
#
LOCAL_PATH := device/oppo/PCLM50

PRODUCT_PROPERTY_OVERRIDES += \
    ro.product.device=PCLM50 \
    ro.product.model=OPPO K7 \
    ro.product.manufacturer=OPPO \
    ro.sf.lcd_density=440 \
    ro.hardware.recovery=qcom \
    persist.sys.timezone=Asia/Shanghai \
    ro.twrp.device_name=Skyward-PCLM50

# ---------------------------------------------------------------- 主题
# 2026-12-26：按用户要求"直接拿 TWRP 去编译"，不再注入 Skyward 定制主题，
# 用 TWRP 自带 ui.xml/splash（buildable/recovery/gui/theme/common）。
# 之前失败根因：device-tree.zip 里没有 theme/dark/images/sk_splash_dark.png，
# 而 device.mk 强制 COPY → ninja 报 "missing and no known rule to make it"。

# ---------------------------------------------------------------- 分区表
PRODUCT_COPY_FILES += \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/twrp.fstab:$(TARGET_COPY_OUT_RECOVERY)/root/system/etc/twrp.fstab)

# ---------------------------------------------------------------- Skyward 脚本
# 2026-12-26：一律用 add-to-product-copy-files-if-exists。
# 设备树以 device-tree.zip 分发，zip 里缺哪个脚本不该让整个编译死在 ninja 的
# "missing and no known rule to make it" 上，缺了就跳过，编出来的镜像照常可用。
PRODUCT_COPY_FILES += \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/recovery/root/sbin/sk-theme.sh:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/sk-theme.sh) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/recovery/root/sbin/sk-vintf.sh:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/sk-vintf.sh) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/recovery/root/sbin/sk-wifi:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/sk-wifi) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/recovery/root/sbin/sk-wifi-connect:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/sk-wifi-connect) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/recovery/root/sbin/sk-cycle-timeout.sh:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/sk-cycle-timeout.sh) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/recovery/root/sbin/sk-adb-sideload.sh:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/sk-adb-sideload.sh)

# ---------------------------------------------------------------- WLAN 模块与固件
# 由 scripts/pull_vendor_blobs.ps1 从真机 /vendor 拉下来后放进 prebuilt/，
# 编进 ramdisk 的 /vendor/lib/modules 与 /vendor/firmware，recovery 不用挂载 vendor 就能 insmod。
PRODUCT_COPY_FILES += \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/modules/cfg80211.ko:$(TARGET_COPY_OUT_RECOVERY)/root/vendor/lib/modules/cfg80211.ko) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/modules/mac80211.ko:$(TARGET_COPY_OUT_RECOVERY)/root/vendor/lib/modules/mac80211.ko) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/modules/rfkill.ko:$(TARGET_COPY_OUT_RECOVERY)/root/vendor/lib/modules/rfkill.ko) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/modules/cnss_prealloc.ko:$(TARGET_COPY_OUT_RECOVERY)/root/vendor/lib/modules/cnss_prealloc.ko) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/modules/cnss_utils.ko:$(TARGET_COPY_OUT_RECOVERY)/root/vendor/lib/modules/cnss_utils.ko) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/modules/cnss_nl.ko:$(TARGET_COPY_OUT_RECOVERY)/root/vendor/lib/modules/cnss_nl.ko) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/modules/cnss_plat_ipc_qmi_svc.ko:$(TARGET_COPY_OUT_RECOVERY)/root/vendor/lib/modules/cnss_plat_ipc_qmi_svc.ko) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/modules/wlan_firmware_service.ko:$(TARGET_COPY_OUT_RECOVERY)/root/vendor/lib/modules/wlan_firmware_service.ko) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/modules/cnss2.ko:$(TARGET_COPY_OUT_RECOVERY)/root/vendor/lib/modules/cnss2.ko) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/modules/qca_cld3_wlan.ko:$(TARGET_COPY_OUT_RECOVERY)/root/vendor/lib/modules/qca_cld3_wlan.ko)

# wpa_supplicant / wpa_cli（从 /vendor/bin 拉）
PRODUCT_COPY_FILES += \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/bin/wpa_supplicant:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/wpa_supplicant) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/bin/wpa_cli:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/wpa_cli) \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/lib64/libwpa_client.so:$(TARGET_COPY_OUT_RECOVERY)/root/system/lib64/libwpa_client.so)

# WLAN 固件目录（整目录拷贝：wlan/ 下的 bdwlan / qca 固件缺一个都连不上）
PRODUCT_COPY_FILES += \
    $(call add-to-product-copy-files-if-exists,$(LOCAL_PATH)/prebuilt/firmware/wlan:$(TARGET_COPY_OUT_RECOVERY)/root/vendor/firmware/wlan)

# ---------------------------------------------------------------- 网络工具
PRODUCT_PACKAGES += \
    dhcpcd \
    iproute2 \
    libwpa_client

# OPPO 是 A-only + _bak 伪双槽：fstab 里不要写 slotselect，TWRP 里 _a/_bak 名字原样保留
