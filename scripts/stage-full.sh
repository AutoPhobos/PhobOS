#!/bin/bash
# Adds branding, the phobos command, the lab and the tools to the live-build
# configuration folder given as $1. Runs inside the builder container.
set -euo pipefail
INC="$1/config/includes.chroot"
SHARE="$INC/usr/share"
ART=/src/branding

echo "-- phobos command, lab and tool list"
install -d "$INC/usr/bin" "$INC/usr/lib/phobos" "$SHARE/phobos"
install -m755 /src/phobos/bin/phobos /src/phobos/bin/phobos-about "$INC/usr/bin/"
rsync -a --exclude __pycache__ /src/phobos/phobos_cli "$INC/usr/lib/phobos/"
rsync -a --exclude __pycache__ /src/lab "$SHARE/phobos/"
rsync -a --exclude __pycache__ /src/tools/ "$SHARE/phobos/tools-build/"
install -m644 /src/tools/tools.toml /src/tools/environment.conf /src/LICENSE "$SHARE/phobos/"
install -m755 /src/tools/smoke.py "$SHARE/phobos/smoke.py"
python3 -I /src/scripts/make_menu.py /src/tools/tools.toml "$INC"

echo "-- Debian packages of the tools"
python3 -I /src/tools/toolslib.py debian-packages > "$1/config/package-lists/tools.list.chroot"

echo "-- downloads of the upstream tools"
# Large archives are fetched here, so they are kept between builds. The hook
# that installs the tools deletes the copy inside the image.
mkdir -p /work/downloads
export PHOBOS_DOWNLOADS=/work/downloads
for tool in $(python3 -I /src/tools/toolslib.py names release); do
    (
        fields=$(python3 -I /src/tools/toolslib.py shell "$tool")
        eval "$fields"
        # shellcheck disable=SC2154  # assigned by the eval above
        python3 -I /src/tools/toolslib.py fetch "$T_url" "$T_sha256" "/tmp/$tool.download"
        rm -f "/tmp/$tool.download"
    )
done
rsync -a --delete /work/downloads/ "$INC/var/cache/phobos-downloads/"

# Settings for the build only. They never become part of the image.
: > "$1/config/environment.chroot"
if [ -n "${HTTPS_PROXY:-}" ]; then
    echo "HTTPS_PROXY=$HTTPS_PROXY" >> "$1/config/environment.chroot"
    if [ -f /proxy-ca.crt ]; then
        install -Dm644 /proxy-ca.crt "$INC/var/cache/phobos-build-ca.crt"
        echo "SSL_CERT_FILE=/var/cache/phobos-build-ca.crt" >> "$1/config/environment.chroot"
    fi
fi

echo "-- artwork"
for size in 16 22 24 32 48 64 128 256 512; do
    install -Dm644 "$ART/logo/phobos-logo-$size.png" \
        "$SHARE/icons/hicolor/${size}x${size}/apps/phobos-logo.png"
done
install -Dm644 "$ART/logo/phobos-logo.svg" "$SHARE/icons/hicolor/scalable/apps/phobos-logo.svg"
install -Dm644 -t "$SHARE/phobos/artwork" "$ART/logo/phobos-wordmark.png"
install -Dm644 -t "$SHARE/backgrounds/phobos" "$ART"/wallpaper/*.jpg "$ART/lightdm/login.jpg"
install -Dm644 -t "$INC/etc/lightdm" "$ART/lightdm/lightdm-gtk-greeter.conf"
install -Dm644 -t "$SHARE/xfce4/terminal/colorschemes" "$ART/xfce/phobos.theme"
install -d "$SHARE/plymouth/themes" "$SHARE/themes" "$INC/boot/grub/themes" "$INC/etc/calamares/branding"
cp -r "$ART/plymouth/phobos" "$SHARE/plymouth/themes/"
cp -r "$ART/gtk/phobos" "$SHARE/themes/"
cp -r "$ART/grub/phobos" "$INC/boot/grub/themes/"
cp -r "$ART/calamares/phobos" "$INC/etc/calamares/branding/"

# GRUB needs its fonts in its own format.
font=/usr/share/fonts/truetype/dejavu
grub-mkfont -s 18 -o "$INC/boot/grub/themes/phobos/dejavu-sans-18.pf2" "$font/DejaVuSans.ttf"
grub-mkfont -s 14 -o "$INC/boot/grub/themes/phobos/dejavu-sans-14.pf2" "$font/DejaVuSans.ttf"
grub-mkfont -s 14 -o "$INC/boot/grub/themes/phobos/dejavu-sans-mono-14.pf2" "$font/DejaVuSansMono.ttf"

# The installer shows the real version.
version=$(cat /src/VERSION)
sed -i "s/\"0\.1\"/\"$version\"/; s/™ 0\.1\"/™ $version\"/" \
    "$INC/etc/calamares/branding/phobos/branding.desc"
