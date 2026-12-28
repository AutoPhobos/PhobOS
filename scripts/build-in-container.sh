#!/bin/bash
# Runs inside the builder container; build.sh starts it.
# Assembles the live-build configuration from the repo, builds the ISO and
# puts it in /out together with its checksum and package list.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8

LOG="/logs/build-$(date -u +%Y%m%d-%H%M%S).log"
exec > >(tee "$LOG") 2>&1
ln -sfn "$(basename "$LOG")" /logs/build-latest.log

VERSION="$(cat /src/VERSION)"
CONF=/work/lb
echo "== PhobOS $VERSION, stage: $STAGE"

echo "== Installing build tools"
# The bare container has no certificates yet. Without a proxy it uses http,
# which is safe because apt checks signatures.
if [ -f /proxy-ca.crt ]; then
    sed -i 's|^URIs: http:|URIs: https:|' /etc/apt/sources.list.d/debian.sources
    printf 'Acquire::https::Proxy "%s";\nAcquire::https::CaInfo "/proxy-ca.crt";\n' \
        "$HTTPS_PROXY" > /etc/apt/apt.conf.d/99proxy
    export SSL_CERT_FILE=/proxy-ca.crt
fi
apt-get update -qq
apt-get install -y -qq --no-install-recommends live-build debootstrap ca-certificates \
    xorriso squashfs-tools mtools dosfstools syslinux-utils isolinux \
    grub-common fonts-dejavu-core rsync python3 >/dev/null

echo "== Starting the package cache"
python3 -I /src/scripts/mirror_cache.py "$MIRROR" /work/packages &
trap 'kill %1' EXIT
sleep 1
CACHE_URL=http://127.0.0.1:3142

echo "== Checking the package names"
sed 's/#.*//' /src/live/package-lists/*.list.chroot | tr ' ' '\n' > /tmp/wanted
python3 -I /src/tools/toolslib.py debian-packages >> /tmp/wanted
sed -i 's/^Components:.*/Components: main contrib non-free non-free-firmware/' /etc/apt/sources.list.d/debian.sources
apt-get update -qq
apt-cache dumpavail | sed -n 's/^Package: //p' | sort -u > /tmp/available
missing=$(grep . /tmp/wanted | sort -u | comm -23 - /tmp/available)
if [ -n "$missing" ]; then
    echo "Not in Debian 13: ${missing//$'\n'/ }" >&2
    exit 1
fi

echo "== Assembling the configuration"
# Unmount leftovers of an interrupted build before deleting its folder.
grep -o " $CONF/[^ ]*" /proc/mounts | sort -r | xargs -r umount -l || true
rm -rf "$CONF"; mkdir -p "$CONF"; cd "$CONF"

lb config noauto \
    --mode debian --distribution trixie --architectures amd64 \
    --archive-areas "main contrib non-free non-free-firmware" \
    --mirror-bootstrap "$CACHE_URL/debian" --mirror-chroot "$CACHE_URL/debian" \
    --mirror-chroot-security "$CACHE_URL/debian-security" \
    --mirror-binary http://deb.debian.org/debian \
    --mirror-binary-security http://deb.debian.org/debian-security \
    --security true --updates true --backports false \
    --apt-recommends false --apt-indices false \
    --binary-images iso-hybrid --bootloaders "syslinux grub-efi" \
    --uefi-secure-boot auto --debian-installer none --memtest none \
    --linux-flavours amd64 --firmware-chroot false \
    --chroot-squashfs-compression-type zstd --chroot-squashfs-compression-level 19 --checksums sha256 \
    --image-name phobos-os \
    --iso-application "PhobOS" --iso-publisher "PhobOS" --iso-volume "PHOBOS_${VERSION//./_}" \
    --bootappend-live-failsafe none \
    --bootappend-live "boot=live components quiet splash hostname=phobos username=phobos user-fullname=PhobOS locales=en_US.UTF-8"

INC=config/includes.chroot
mkdir -p "$INC" config/package-lists config/hooks/normal config/rootfs
# The boot image is on the ISO itself, and the installer makes a new one. A
# second copy inside the system would only take up 90 MB.
echo 'boot/initrd.img-*' > config/rootfs/excludes
# Larger blocks compress better.
export MKSQUASHFS_OPTIONS="-b 1M"
rsync -a /src/live/includes.chroot/ "$INC/"
cp /src/live/package-lists/base.list.chroot config/package-lists/
install -Dm644 /src/VERSION "$INC/usr/share/phobos/version"

# Boot menus of the ISO: our files are merged over live-build's templates.
BOOT=config/bootloaders
mkdir -p "$BOOT"
cp -r /src/live/bootloaders/. "$BOOT/"
cp -r /src/branding/grub/phobos "$BOOT/grub-pc/"
bash /src/scripts/grub-fonts.sh "$BOOT/grub-pc/phobos"
cp /src/branding/isolinux/splash.png /src/branding/isolinux/stdmenu.cfg "$BOOT/syslinux_common/"

# Hooks run in name order inside the new system: 0xxx is the base system, 1xxx
# belongs to the full stage, 9xxx cleans up.
cp /src/live/hooks/0*.hook.chroot /src/live/hooks/9*.hook.chroot config/hooks/normal/
if [ "$STAGE" = full ]; then
    cp /src/live/package-lists/*.list.chroot config/package-lists/
    cp /src/live/hooks/*.hook.chroot config/hooks/normal/
    bash /src/scripts/stage-full.sh "$PWD"
fi
chmod +x config/hooks/normal/*.hook.chroot

if [ "${CHECK_ONLY:-}" = 1 ]; then exit 0; fi
echo "== Building (this takes a while)"
lb build

echo "== Collecting results"
ISO="phobos-os-$VERSION-amd64.iso"
mv phobos-os-amd64.hybrid.iso "/out/$ISO"
cp phobos-os-amd64.packages "/out/$ISO.packages" 2>/dev/null || true
(cd /out && sha256sum "$ISO" > "$ISO.sha256")
chown -R "$HOST_UID:$HOST_GID" /out /logs

SIZE=$(stat -c %s "/out/$ISO")
echo "== Done: out/$ISO, $((SIZE / 1024 / 1024)) MiB"
# GitHub takes no larger files as a download.
if [ "$SIZE" -ge $((2 * 1024 * 1024 * 1024)) ]; then
    echo "The ISO is over GitHub's limit of 2 GiB." >&2
    exit 1
fi
