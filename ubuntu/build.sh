#!/bin/bash
# Build Ubuntu Base 24.04.3 arm64 initramfs for OPPO K7 (SM7250)
# Reuses r79 Linux 5.10.276 kernel (with CONFIG_INPUT_UINPUT, GT9886 touch, DRM fbdev).
set -euo pipefail
WS="${GITHUB_WORKSPACE:-$PWD}"
cd "$WS"
R79_SHA="d651066290a46eaf5af3339d7a454457902ec0d6"
UBUNTU_URL="https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.3-base-arm64.tar.gz"
ALPINE_TAR="https://dl-cdn.alpinelinux.org/alpine/v3.25/releases/aarch64/alpine-minirootfs-3.25.1-aarch64.tar.gz"
EXTRA_APK="https://dl-cdn.alpinelinux.org/alpine/v3.25/main/aarch64/busybox-extras-1.38.0-r13.apk"
SUMMARY="$WS/ubuntu/last-build.log"
mkdir -p "$WS/ubuntu/out"
: > "$SUMMARY"
say() { echo "$@" | tee -a "$SUMMARY"; }

publish() {
  [ -n "${GITHUB_ACTIONS:-}" ] || return 0
  cp -f "$SUMMARY" ubuntu/last-build.log 2>/dev/null || true
  if [ -f boot-ubuntu-avb.img ]; then
    mkdir -p ubuntu/out
    cp -f boot-ubuntu-avb.img ubuntu/out/boot-ubuntu-avb.img
    cp -f ubuntu-initramfs.cpio.gz ubuntu/out/ubuntu-initramfs.cpio.gz
    ( cd ubuntu/out && sha256sum boot-ubuntu-avb.img ubuntu-initramfs.cpio.gz > SHA256SUMS.txt )
  fi
  git add -A ubuntu >/dev/null 2>&1 || true
  git -c user.name=github-actions -c user.email=actions@github.com \
      commit -m "ci(ubuntu): build Ubuntu 24.04 initramfs + boot-ubuntu-avb.img [skip ci]" >/dev/null 2>&1 || true
  git rebase --abort >/dev/null 2>&1 || true
  git pull --rebase -q origin main >/dev/null 2>&1 || true
  git push -q origin HEAD:main >/dev/null 2>&1 || true
}
trap publish EXIT

say "== [1/7] download Ubuntu Base 24.04.3 arm64 =="
rm -rf /tmp/ubirfs && mkdir -p /tmp/ubirfs
curl -fsSL -m 300 -o /tmp/ubuntu-base.tar.gz "$UBUNTU_URL"
ls -lh /tmp/ubuntu-base.tar.gz | tee -a "$SUMMARY"
tar -xzf /tmp/ubuntu-base.tar.gz -C /tmp/ubirfs
du -sh /tmp/ubirfs | tee -a "$SUMMARY"

say "== [2/7] fetch arm64 debs (dropbear-bin + iproute2 + deps) =="
rm -rf /tmp/ubdebs && mkdir -p /tmp/ubdebs
for comp in main universe; do
  curl -fsSL -m 120 "https://ports.ubuntu.com/ubuntu-ports/dists/noble/$comp/binary-arm64/Packages.gz" \
    | gzip -dc > "/tmp/Packages-$comp"
done
for spec in main:iproute2 main:libbpf1 main:libelf1t64 main:libcap2 main:libmnl0 main:libxtables12 \
            universe:dropbear-bin universe:libtomcrypt1 universe:libtommath1; do
  comp="${spec%%:*}"; pkg="${spec##*:}"
  path=$(awk -v pkg="$pkg" 'BEGIN{RS="";FS="\n"} $1=="Package: "pkg {for(i=1;i<=NF;i++) if($i ~ /^Filename: /){print substr($i,11); exit}}' "/tmp/Packages-$comp")
  [ -n "$path" ] || { say "FATAL: package $pkg not found in $comp"; exit 1; }
  curl -fsSL -m 120 -o "/tmp/ubdebs/$(basename "$path")" "https://ports.ubuntu.com/ubuntu-ports/$path"
done
for d in /tmp/ubdebs/*.deb; do
  dpkg-deb -x "$d" /tmp/ubirfs
done
[ -x /tmp/ubirfs/usr/sbin/dropbear ] || { say "FATAL: dropbear missing"; exit 1; }
[ -x /tmp/ubirfs/usr/bin/ip ] || [ -x /tmp/ubirfs/bin/ip ] || { say "FATAL: iproute2 missing"; exit 1; }
say "dropbear + iproute2 extracted into Ubuntu rootfs"

say "== [3/7] add Alpine busybox-extras udhcpd (musl loader) =="
rm -rf /tmp/alpine-tools && mkdir -p /tmp/alpine-tools
curl -fsSL -m 180 -o /tmp/alpine-tools/alpine.tar.gz "$ALPINE_TAR"
curl -fsSL -m 60 -o /tmp/alpine-tools/busybox-extras.apk "$EXTRA_APK"
mkdir -p /tmp/alpine-tools/root /tmp/alpine-tools/apk
tar -xzf /tmp/alpine-tools/alpine.tar.gz -C /tmp/alpine-tools/root lib/ld-musl-aarch64.so.1 2>/dev/null || \
  tar -xzf /tmp/alpine-tools/alpine.tar.gz -C /tmp/alpine-tools/root
tar -xzf /tmp/alpine-tools/busybox-extras.apk -C /tmp/alpine-tools/apk 2>/dev/null || true
cp /tmp/alpine-tools/root/lib/ld-musl-aarch64.so.1 /tmp/ubirfs/usr/lib/
cp /tmp/alpine-tools/apk/bin/busybox-extras /tmp/ubirfs/usr/bin/
chmod +x /tmp/ubirfs/usr/bin/busybox-extras

say "== [4/7] reuse fbkbd from r79 initramfs =="
curl -fsSL -m 120 -o /tmp/r79-initramfs.cpio.gz \
  "https://raw.githubusercontent.com/zxcv1779/-k7-kernel-/$R79_SHA/k510/out/initramfs.cpio.gz"
rm -rf /tmp/r79irfs && mkdir -p /tmp/r79irfs
( cd /tmp/r79irfs && gzip -dc /tmp/r79-initramfs.cpio.gz | cpio -id --quiet )
[ -x /tmp/r79irfs/usr/bin/fbkbd ] || { say "FATAL: fbkbd not found in r79 initramfs"; exit 1; }
cp /tmp/r79irfs/usr/bin/fbkbd /tmp/ubirfs/usr/bin/fbkbd
chmod +x /tmp/ubirfs/usr/bin/fbkbd

say "== [5/7] install /init + pack Ubuntu initramfs =="
cp ubuntu/init /tmp/ubirfs/init && chmod +x /tmp/ubirfs/init
rm -rf /tmp/ubirfs/var/lib/apt/lists/* /tmp/ubirfs/var/cache/apt/archives/* 2>/dev/null || true
( cd /tmp/ubirfs && find . -print | cpio -o -H newc 2>/dev/null | gzip -9 ) > ubuntu-initramfs.cpio.gz
ls -lh ubuntu-initramfs.cpio.gz | tee -a "$SUMMARY"
IRFS_BYTES=$(stat -c%s ubuntu-initramfs.cpio.gz)
if [ "$IRFS_BYTES" -gt 60000000 ]; then
  say "FATAL: Ubuntu initramfs too large ($IRFS_BYTES bytes > 60MB)"; exit 1
fi

say "== [6/7] repack using r79 kernel/DTB =="
curl -fsSL -m 180 -o /tmp/boot-r79.img \
  "https://raw.githubusercontent.com/zxcv1779/-k7-kernel-/$R79_SHA/k510/out/boot.img"
git clone -q --depth 1 --branch lineage-22.2 https://github.com/LineageOS/android_system_tools_mkbootimg.git /tmp/mkb || true
rm -rf /tmp/unpacked && mkdir -p /tmp/unpacked
python3 /tmp/mkb/unpack_bootimg.py --boot_img /tmp/boot-r79.img --out /tmp/unpacked >/dev/null
python3 /tmp/mkb/mkbootimg.py \
  --kernel /tmp/unpacked/kernel \
  --ramdisk ubuntu-initramfs.cpio.gz \
  --dtb /tmp/unpacked/dtb \
  --base 0x00000000 --kernel_offset 0x00008000 --ramdisk_offset 0x01000000 \
  --tags_offset 0x00000100 --pagesize 4096 --header_version 2 \
  --cmdline "earlycon=qcom_geni,0x888000 console=ttyMSM0,115200n8 console=tty1 fbcon=rotate:1 loglevel=8 ignore_loglevel keep_bootcon clk_ignore_unused pd_ignore_unused regulator_ignore_unused" \
  -o boot-ubuntu.img
ls -lh boot-ubuntu.img | tee -a "$SUMMARY"

say "== [7/7] AVB footer + publish =="
git clone -q --depth 1 --branch lineage-22.2 https://github.com/LineageOS/android_external_avb.git /tmp/avb || true
openssl genrsa -out /tmp/k7_avb_key.pem 4096 >/dev/null 2>&1
cp -f boot-ubuntu.img boot-ubuntu-avb.img
python3 -c "import struct; p='boot-ubuntu-avb.img'; b=bytearray(open(p,'rb').read()); b[44:48]=struct.pack('<I',0x18000179); open(p,'wb').write(b)"
python3 /tmp/avb/avbtool.py add_hash_footer --image boot-ubuntu-avb.img \
  --partition_size 100663296 --partition_name boot \
  --key /tmp/k7_avb_key.pem --algorithm SHA256_RSA4096 2>&1 | tail -8 | tee -a "$SUMMARY"
python3 -c "import sys; d=open('boot-ubuntu-avb.img','rb').read(); print('boot-ubuntu-avb.img magic=', d[-64:-60], 'size=', len(d)); sys.exit(0 if d[-64:-60]==b'AVBf' else 1)"
ls -lh boot-ubuntu-avb.img | tee -a "$SUMMARY"
say "RESULT: OK (Ubuntu 24.04.3 arm64 initramfs + r79 kernel + dropbear SSH + fbkbd)"
