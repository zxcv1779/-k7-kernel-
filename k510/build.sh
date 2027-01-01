#!/bin/bash
# Linux 5.10 LTS (SM7250 / OPPO K7 PCLM50) cloud build driver.
# Invoked by .github/workflows/kernel-5.10.yml on ubuntu-24.04 runners.
set -uo pipefail
WS="${GITHUB_WORKSPACE:-$PWD}"
cd "$WS"
K7_GPU_DTB="${K7_GPU_DTB:-sm7250-oppo-pclm50-gpu.dtb}"
mkdir -p "$WS/art"
SUMMARY="$WS/art/build-summary.log"
: > "$SUMMARY"
LOG=/tmp/build.log
: > "$LOG"

say() { echo "$@" | tee -a "$SUMMARY"; }

publish() {
  [ -n "${GITHUB_ACTIONS:-}" ] || return 0
  cp -f "$SUMMARY" k510/last-build.log 2>/dev/null || true
  if [ -f boot.img ]; then
    mkdir -p k510/out
    cp -f boot.img k510/out/boot.img 2>/dev/null || true
    cp -f boot-gpu.img k510/out/boot-gpu.img 2>/dev/null || true
    cp -f boot-avb.img k510/out/boot-avb.img 2>/dev/null || true
    cp -f boot-gpu-avb.img k510/out/boot-gpu-avb.img 2>/dev/null || true
    cp -f "art/${K7_DTB}" k510/out/ 2>/dev/null || true
    cp -f "art/${K7_GPU_DTB}" k510/out/ 2>/dev/null || true
    cp -f initramfs.cpio.gz k510/out/ 2>/dev/null || true
    cp -f "$KOUT/System.map" k510/out/System.map 2>/dev/null || true
    ( cd k510/out && sha256sum boot.img boot-gpu.img boot-avb.img boot-gpu-avb.img initramfs.cpio.gz "${K7_DTB}" "${K7_GPU_DTB}" > SHA256SUMS.txt 2>/dev/null || true )
  fi
  git checkout -- initramfs/init >/dev/null 2>&1 || true
  git add -A k510 >/dev/null 2>&1 || true
  git -c user.name=github-actions -c user.email=actions@github.com \
      commit -m "ci(5.10): build log + unpacked k510 files [skip ci]" >/dev/null 2>&1 || true
  git rebase --abort >/dev/null 2>&1 || true
  git pull --rebase -q origin main >/dev/null 2>&1 || true
  git push -q origin HEAD:main >/dev/null 2>&1 || true
}
trap publish EXIT

say "== [1/8] fetch Linux $K510_VER =="
rm -rf kernel
if ! curl -fsSL --retry 3 -o /tmp/linux.tar.xz \
    "https://cdn.kernel.org/pub/linux/kernel/v5.x/linux-${K510_VER}.tar.xz"; then
  say "FATAL: kernel tarball download failed"; exit 1
fi
if ! tar -xJf /tmp/linux.tar.xz; then
  say "FATAL: tar extract failed"; exit 1
fi
mv "linux-${K510_VER}" kernel || { say "FATAL: mv kernel dir failed"; exit 1; }
head -5 kernel/Makefile | tee -a "$SUMMARY"
ccache -M "${CCACHE_MAXSIZE:-2G}" || true
ccache -z || true

say "== [2/8] apply k510/apply.py =="
if ! python3 k510/apply.py kernel 2>&1 | tee -a "$SUMMARY"; then
  say "FATAL: apply.py failed"; exit 1
fi

say "== [3/8] configure =="
cd kernel
if ! make O="$KOUT" ARCH=arm64 defconfig >/tmp/cfg.log 2>&1; then
  say "FATAL: defconfig failed"; tail -30 /tmp/cfg.log >> "$SUMMARY"; exit 1
fi
while IFS= read -r line; do
  case "$line" in ''|'#'*) continue;; esac
  name="${line%%=*}"; val="${line#*=}"
  name="${name#CONFIG_}"
  case "$val" in
    m) scripts/config --file "$KOUT/.config" --module "$name" ;;
    n) scripts/config --file "$KOUT/.config" --disable "$name" ;;
    *) scripts/config --file "$KOUT/.config" --enable "$name" ;;
  esac
done < ../k510/k7-510.fragment
if ! make O="$KOUT" ARCH=arm64 olddefconfig >/tmp/cfg2.log 2>&1; then
  say "FATAL: olddefconfig failed"; tail -30 /tmp/cfg2.log >> "$SUMMARY"; exit 1
fi
{
  echo "========== KEY CONFIG =========="
  grep -E 'CONFIG_ARM64=|CONFIG_SM_GCC_7250=|CONFIG_SM_GPUCC_7250=|CONFIG_PINCTRL_SM7250=|CONFIG_QCOM_CLK_RPMH=|CONFIG_QCOM_RPMHPD=|CONFIG_SCSI_UFS_QCOM=|CONFIG_PHY_QCOM_QMP=|CONFIG_SERIAL_QCOM_GENI=|CONFIG_SERIAL_QCOM_GENI_CONSOLE=|CONFIG_FB_SIMPLE=|CONFIG_FRAMEBUFFER_CONSOLE=|CONFIG_FONT_8x16=|CONFIG_USB_DWC3=|CONFIG_USB_DWC3_QCOM=|CONFIG_PHY_QCOM_USB_SNPS_FEMTO_V2=|CONFIG_USB_CONFIGFS=|CONFIG_USB_CONFIGFS_ACM=|CONFIG_DRM_MSM=|CONFIG_ARM_SMMU=|CONFIG_SPI_QCOM_GENI=|CONFIG_INPUT_TOUCHSCREEN=|CONFIG_INPUT_EVDEV=|CONFIG_DEBUG_INFO=|LOCALVERSION=' "$KOUT/.config" || true
} | tee -a "$SUMMARY"

say "== [4/8] build Image + dtb (this is the long step) =="
export LC_ALL=C LANG=C
make -k O="$KOUT" ARCH=arm64 -j"$(nproc)" Image "qcom/${K7_DTB}" "qcom/${K7_GPU_DTB}" 2>&1 | tee "$LOG" || true
{
  echo "========== KERNEL BUILD: ERRORS SUMMARIES =========="
  grep -nE 'error:|Error [12]|undefined reference|No rule to make target|dangerous|ERROR|Warning \(' "$LOG" | head -120 || true
  echo "========== KERNEL BUILD: TAIL 60 =========="
  tail -60 "$LOG"
  echo "========== ARTIFACT PROBE =========="
  ls -l "$KOUT/arch/arm64/boot/Image" "$KOUT/arch/arm64/boot/dts/qcom/${K7_DTB}" "$KOUT/arch/arm64/boot/dts/qcom/${K7_GPU_DTB}" 2>&1 || true
} | tee -a "$SUMMARY"
cp -f "$LOG" "$WS/art/build.log" 2>/dev/null || true
ccache -s | tee -a "$SUMMARY" || true
cd "$WS"

say "== [5/8] fbkbd (aarch64 static) =="
if ! python3 scripts/gen_font.py kernel/lib/fonts/font_8x16.c tools/fbkbd/font8x16.h 2>>"$SUMMARY"; then
  say "WARN: gen_font failed, fallback to zero font"
  printf 'static const unsigned char font8x16[256*16] = {0};\n' > tools/fbkbd/font8x16.h
fi
aarch64-linux-gnu-gcc -O2 -static -Wall -Wextra -I/usr/aarch64-linux-gnu/include -o fbkbd tools/fbkbd/fbkbd.c -I tools/fbkbd 2>&1 | head -30 | tee -a "$SUMMARY" || true
if [ -x fbkbd ]; then aarch64-linux-gnu-strip fbkbd || true; fi
ls -l fbkbd 2>&1 | tee -a "$SUMMARY" || true

say "== [6/8] initramfs =="
if curl -fsSL -m 240 -o /tmp/alpine.tar.gz "$ALPINE_TAR"; then
  rm -rf /tmp/irfs && mkdir -p /tmp/irfs
  tar -xzf /tmp/alpine.tar.gz -C /tmp/irfs || true
  cp initramfs/init /tmp/irfs/init && chmod +x /tmp/irfs/init
  mkdir -p /tmp/irfs/usr/bin
  [ -x fbkbd ] && cp fbkbd /tmp/irfs/usr/bin/fbkbd && chmod +x /tmp/irfs/usr/bin/fbkbd
  # 往 aarch64 rootfs 装 dropbear(SSH) + busybox-extras(udhcpd)
  APKSTATIC_URL="https://dl-cdn.alpinelinux.org/alpine/v3.25/main/x86_64/apk-tools-static-3.0.15-r0.apk"
  if curl -fsSL -m 120 -o /tmp/apk-tools-static.apk "$APKSTATIC_URL"; then
    rm -rf /tmp/apkstatic && mkdir -p /tmp/apkstatic
    tar -xzf /tmp/apk-tools-static.apk -C /tmp/apkstatic 2>/dev/null || true
    if [ -x /tmp/apkstatic/sbin/apk.static ]; then
      /tmp/apkstatic/sbin/apk.static --root /tmp/irfs --arch aarch64 \
        --allow-untrusted --no-cache --no-scripts \
        add dropbear busybox-extras 2>&1 | tail -15 | tee -a "$SUMMARY" || true
    else
      say "WARN: apk.static not found"
    fi
  else
    say "WARN: apk-tools-static download failed (dropbear/udhcpd missing)"
  fi
  [ -x /tmp/irfs/usr/sbin/dropbear ] && say "SSH: dropbear installed" || say "WARN: dropbear missing"
  [ -x /tmp/irfs/bin/busybox-extras ] && say "DHCP: busybox-extras installed" || say "WARN: busybox-extras missing"
  if [ -d k510/firmware ]; then
    mkdir -p /tmp/irfs/lib/firmware/qcom
    find k510/firmware -maxdepth 2 -type f ! -name 'README*' -exec cp {} /tmp/irfs/lib/firmware/qcom/ \;
    cp /tmp/irfs/lib/firmware/qcom/* /tmp/irfs/lib/firmware/ 2>/dev/null || true
    echo "--- packed firmware ---" | tee -a "$SUMMARY"
    ls -l /tmp/irfs/lib/firmware/qcom/ | tee -a "$SUMMARY" || true
  fi
  rm -rf /tmp/irfs/var/cache/apk/*
  ( cd /tmp/irfs && find . | cpio -o -H newc 2>/dev/null | gzip -9 ) > initramfs.cpio.gz
  ls -l initramfs.cpio.gz | tee -a "$SUMMARY" || true
else
  say "WARN: alpine download failed"
fi

say "== [7/8] boot.img =="
if [ -f "$KOUT/arch/arm64/boot/Image" ] && [ -f "$KOUT/arch/arm64/boot/dts/qcom/${K7_DTB}" ] && [ -f initramfs.cpio.gz ]; then
  git clone -q --depth 1 --branch lineage-22.2 https://github.com/LineageOS/android_system_tools_mkbootimg.git /tmp/mkb || true
  python3 /tmp/mkb/mkbootimg.py \
    --kernel "$KOUT/arch/arm64/boot/Image" \
    --ramdisk initramfs.cpio.gz \
    --dtb "$KOUT/arch/arm64/boot/dts/qcom/${K7_DTB}" \
    --base 0x00000000 --kernel_offset 0x00008000 --ramdisk_offset 0x01000000 \
    --tags_offset 0x00000100 --pagesize 4096 --header_version 2 \
    --cmdline "$K7_CMDLINE" \
    -o boot.img 2>&1 | tee -a "$SUMMARY" || true
  ls -l boot.img 2>&1 | tee -a "$SUMMARY" || true
  if [ -f "$KOUT/arch/arm64/boot/dts/qcom/${K7_GPU_DTB}" ]; then
    python3 /tmp/mkb/mkbootimg.py \
      --kernel "$KOUT/arch/arm64/boot/Image" \
      --ramdisk initramfs.cpio.gz \
      --dtb "$KOUT/arch/arm64/boot/dts/qcom/${K7_GPU_DTB}" \
      --base 0x00000000 --kernel_offset 0x00008000 --ramdisk_offset 0x01000000 \
      --tags_offset 0x00000100 --pagesize 4096 --header_version 2 \
      --cmdline "$K7_CMDLINE" \
      -o boot-gpu.img 2>&1 | tee -a "$SUMMARY" || true
    ls -l boot-gpu.img 2>&1 | tee -a "$SUMMARY" || true
  else
    say "WARN: boot-gpu.img skipped (missing ${K7_GPU_DTB})"
  fi

  # K7 ABL requires a valid AVB footer; without it fastboot returns Load Error.
  say "== [7b/8] AVB hash footer (boot-avb.img / boot-gpu-avb.img) =="
  git clone -q --depth 1 --branch lineage-22.2 https://github.com/LineageOS/android_external_avb.git /tmp/avb || true
  openssl genrsa -out /tmp/k7_avb_key.pem 4096 >/dev/null 2>&1 || true
  if [ ! -f /tmp/avb/avbtool.py ] || [ ! -s /tmp/k7_avb_key.pem ]; then
    say "FATAL: avbtool or key missing"
    exit 1
  fi
  for pair in "boot.img:boot-avb.img" "boot-gpu.img:boot-gpu-avb.img"; do
    src="${pair%%:*}"; dst="${pair##*:}"
    [ -f "$src" ] || continue
    cp -f "$src" "$dst"
    python3 -c "import struct; p='${dst}'; b=bytearray(open(p,'rb').read()); b[44:48]=struct.pack('<I',0x18000179); open(p,'wb').write(b)"
    python3 /tmp/avb/avbtool.py add_hash_footer --image "$dst" --partition_size 100663296 --partition_name boot --key /tmp/k7_avb_key.pem --algorithm SHA256_RSA4096 2>&1 | tee -a "$SUMMARY" || true
    ls -l "$dst" 2>&1 | tee -a "$SUMMARY" || true
    python3 -c "import sys; d=open('${dst}','rb').read(); print('${dst} AVBf_magic=', d[-64:-60], 'size=', len(d), 'osv=', hex(int.from_bytes(d[44:48],'little'))); sys.exit(0 if d[-64:-60]==b'AVBf' else 1)" | tee -a "$SUMMARY" || { say "FATAL: ${dst} missing AVB footer"; exit 1; }
  done
else
  say "WARN: boot.img skipped (missing Image/dtb/initramfs)"
fi

say "== [8/8] collect artifacts =="
cp "$KOUT/arch/arm64/boot/Image" art/ 2>/dev/null || true
cp "$KOUT/arch/arm64/boot/dts/qcom/${K7_DTB}" art/ 2>/dev/null || true
cp "$KOUT/arch/arm64/boot/dts/qcom/${K7_GPU_DTB}" art/ 2>/dev/null || true
cp "$KOUT/.config" art/config.txt 2>/dev/null || true
cp "$KOUT/System.map" art/ 2>/dev/null || true
cp "$KOUT/Module.symvers" art/ 2>/dev/null || true
cp initramfs.cpio.gz boot.img boot-gpu.img boot-avb.img boot-gpu-avb.img fbkbd art/ 2>/dev/null || true
ls -la art | tee -a "$SUMMARY"

if [ -f art/Image ] && [ -f "art/${K7_DTB}" ] && [ -f art/boot.img ]; then
  say "RESULT: OK (Image + ${K7_DTB} + boot.img + boot-gpu=${K7_GPU_DTB})"
  exit 0
else
  say "RESULT: INCOMPLETE"
  exit 1
fi
