#
# twrp_PCLM50.mk — Skyward-Recovery for OPPO K7
#
# AOSP 12.1 起 embedded.mk 已被移除，改用 base.mk
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/base.mk)
$(call inherit-product, vendor/twrp/config/common.mk)
$(call inherit-product, device/oppo/PCLM50/device.mk)

PRODUCT_DEVICE          := PCLM50
PRODUCT_NAME            := twrp_PCLM50
PRODUCT_BRAND           := OPPO
PRODUCT_MODEL           := OPPO K7
PRODUCT_MANUFACTURER    := OPPO

PRODUCT_GMS_CLIENTID_BASE := android-oppo
