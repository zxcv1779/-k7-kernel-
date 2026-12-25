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
# 两套配色都塞进 ramdisk，init 的 sk-theme.sh 按 /persist/skyward/theme 挑一套顶到 /twres/ui.xml，
# 图片放 /twres/images（TWRP 按 resource 名去这里找，两套文件名不冲突）
PRODUCT_COPY_FILES += \
    $(LOCAL_PATH)/theme/dark/ui.xml:$(TARGET_COPY_OUT_RECOVERY)/root/twres/skyward/dark/ui.xml \
    $(LOCAL_PATH)/theme/light/ui.xml:$(TARGET_COPY_OUT_RECOVERY)/root/twres/skyward/light/ui.xml

# 第一屏：TWRP 的 gui 初始化时先加载 /twres/splash.xml（teamwin 官方机制），
# 由 sk-theme.sh 按配色把对应 splash.xml 顶上去，实现"进 recovery 先出 SKYWARD 启动页"。
PRODUCT_COPY_FILES += \
    $(LOCAL_PATH)/theme/dark/splash.xml:$(TARGET_COPY_OUT_RECOVERY)/root/twres/skyward/dark/splash.xml \
    $(LOCAL_PATH)/theme/light/splash.xml:$(TARGET_COPY_OUT_RECOVERY)/root/twres/skyward/light/splash.xml

PRODUCT_COPY_FILES += \
    $(LOCAL_PATH)/theme/dark/images/sk_splash_dark.png:$(TARGET_COPY_OUT_RECOVERY)/root/twres/images/sk_splash_dark.png \
    $(LOCAL_PATH)/theme/light/images/sk_splash_light.png:$(TARGET_COPY_OUT_RECOVERY)/root/twres/images/sk_splash_light.png

# ---------------------------------------------------------------- 分区表
PRODUCT_COPY_FILES += \
    $(LOCAL_PATH)/twrp.fstab:$(TARGET_COPY_OUT_RECOVERY)/root/system/etc/twrp.fstab

# ---------------------------------------------------------------- Skyward 脚本
PRODUCT_COPY_FILES += \
    $(LOCAL_PATH)/recovery/root/sbin/sk-theme.sh:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/sk-theme.sh \
    $(LOCAL_PATH)/recovery/root/sbin/sk-vintf.sh:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/sk-vintf.sh \
    $(LOCAL_PATH)/recovery/root/sbin/sk-wifi:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/sk-wifi \
    $(LOCAL_PATH)/recovery/root/sbin/sk-wifi-connect:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/sk-wifi-connect \
    $(LOCAL_PATH)/recovery/root/sbin/sk-cycle-timeout.sh:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/sk-cycle-timeout.sh \
    $(LOCAL_PATH)/recovery/root/sbin/sk-adb-sideload.sh:$(TARGET_COPY_OUT_RECOVERY)/root/sbin/sk-adb-sideload.sh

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
