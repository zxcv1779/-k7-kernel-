#!/sbin/sh
# Skyward-Recovery · VINTF manifest 补丁
#
# 问题（2026-12-25 真机实测）：
#   TWRP 的 Keymaster_Ver 会用 ro.board.platform 拼出带平台后缀的 manifest 文件名，
#   本机 ro.board.platform = sm7150，于是它去找
#       /vendor/etc/vintf/manifest_sm7150.xml
#   而 OPPO 原厂 vendor 里只有 manifest.xml（没有平台后缀那份），
#   结果 TWRP 打印：
#       I:Keymaster_Ver::Unable to find vendor manifest on the device. Setting to default value.
#   keymaster 版本判定错误 → HIDL keymaster@4.0 注册/选用失败
#   → fscrypt_unlock_user_key 返回 fail → data 解不开。
#
# 实测验证：在已有 TWRP 里手动 bind mount 注入 manifest_sm7150.xml 后重启 recovery，
#   日志立刻变成：I:Keymaster_Ver::Using keymaster version '4.x' for decryption
#   keymaster_ver=4.0
#
# 做法：等 vendor 挂载完成后，把原厂 manifest.xml 复制成带平台名的副本，
#       用 bind mount 覆盖 /vendor/etc/vintf（原分区是 erofs 只读，不能真写）。

LOG=/tmp/sk-vintf.log
exec >>"$LOG" 2>&1
echo "=== sk-vintf start $(date) ==="

# 等 vendor 分区挂出来（erofs，通常 mount_all 阶段完成）
i=0
while [ $i -lt 120 ]; do
    [ -f /vendor/etc/vintf/manifest.xml ] && break
    sleep 0.5
    i=$((i + 1))
done

if [ ! -f /vendor/etc/vintf/manifest.xml ]; then
    echo "vendor manifest 未出现，跳过"
    exit 0
fi

# 已经是 bind mount 过的（重复执行保护）
if [ -f /vendor/etc/vintf/manifest_sm7150.xml ]; then
    echo "manifest_sm7150.xml 已存在，无需处理"
    exit 0
fi

mkdir -p /tmp/vintf_ov
cp -f /vendor/etc/vintf/manifest.xml /tmp/vintf_ov/manifest.xml
cp -f /vendor/etc/vintf/manifest.xml /tmp/vintf_ov/manifest_sm7150.xml
cp -f /vendor/etc/vintf/manifest.xml /tmp/vintf_ov/manifest_lito.xml
cp -f /vendor/etc/vintf/compatibility_matrix.xml /tmp/vintf_ov/ 2>/dev/null

mount --bind /tmp/vintf_ov /vendor/etc/vintf
echo "bind mount 结果: $?"
ls -l /vendor/etc/vintf/
echo "关键声明确认:"
grep -A3 "android.hardware.keymaster" /vendor/etc/vintf/manifest_sm7150.xml | head -8
echo "=== sk-vintf done ==="
