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
sed -i "s|^URIs: .*/debian$|URIs: $MIRROR|; s|^URIs: .*/debian-security$|URIs: $SECURITY|" \
    /etc/apt/sources.list.d/debian.sources
apt-get update -qq
apt-get install -y -qq --no-install-recommends live-build debootstrap ca-certificates \
    xorriso squashfs-tools mtools dosfstools syslinux-utils isolinux \
    grub-common fonts-dejavu-core rsync python3 >/dev/null

echo "== Assembling the configuration"
# Unmount leftovers of an interrupted build before deleting its folder.
grep -o " $CONF/[^ ]*" /proc/mounts | sort -r | xargs -r umount -l || true
rm -rf "$CONF"; mkdir -p "$CONF"; cd "$CONF"

lb config noauto \
    --mode debian --distribution trixie --architectures amd64 \
    --archive-areas "main contrib non-free non-free-firmware" \
    --mirror-bootstrap "$MIRROR" --mirror-chroot "$MIRROR" \
    --mirror-chroot-security "$SECURITY" \
    --mirror-binary http://deb.debian.org/debian \
    --mirror-binary-security http://security.debian.org/debian-security \
    --security true --updates true --backports false \
    --apt-recommends false --apt-indices false \
    --binary-images iso-hybrid --bootloaders "syslinux grub-efi" \
    --uefi-secure-boot auto --debian-installer none --memtest none \
    --linux-flavours amd64 --firmware-chroot true \
    --chroot-squashfs-compression-type zstd --checksums sha256 \
    --image-name phobos-os \
    --iso-application "PhobOS" --iso-publisher "PhobOS" --iso-volume "PHOBOS_${VERSION//./_}" \
    --bootappend-live "boot=live components quiet splash hostname=phobos username=phobos user-fullname=PhobOS locales=en_US.UTF-8"

INC=config/includes.chroot
mkdir -p "$INC" config/package-lists config/hooks/normal
rsync -a /src/live/includes.chroot/ "$INC/"
cp /src/live/package-lists/base.list.chroot config/package-lists/
install -Dm644 /src/VERSION "$INC/usr/share/phobos/version"

# Hooks run in name order inside the new system. 0xxx is the base system.
cp /src/live/hooks/0*.hook.chroot config/hooks/normal/
if [ "$STAGE" = full ]; then
    cp /src/live/package-lists/*.list.chroot config/package-lists/
    cp /src/live/hooks/*.hook.chroot config/hooks/normal/
    bash /src/scripts/stage-full.sh "$PWD"
fi
chmod +x config/hooks/normal/*.hook.chroot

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
if [ "$SIZE" -ge 5000000000 ]; then
    echo "The ISO is over the 5 GB limit." >&2
    exit 1
fi
