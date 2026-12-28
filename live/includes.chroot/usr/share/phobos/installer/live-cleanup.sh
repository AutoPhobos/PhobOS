#!/bin/sh
# Runs inside the freshly installed system, before its first boot.
# The live user never gets here: it only exists in the live system's memory.
set -e
export DEBIAN_FRONTEND=noninteractive

# Removing these packages would rebuild the boot image at once, and the
# installer does that anyway two steps later. Skip the first time.
conf=/etc/initramfs-tools/update-initramfs.conf
sed -i 's/^update_initramfs=.*/update_initramfs=no/' "$conf"
apt-get purge -y live-boot live-boot-initramfs-tools live-config live-config-systemd calamares
sed -i 's/^update_initramfs=.*/update_initramfs=yes/' "$conf"
rm -f /usr/share/applications/phobos-install.desktop /etc/xdg/autostart/phobos-live-desktop.desktop /usr/lib/phobos/live-desktop
rm -rf /etc/calamares /etc/live

# Our hosts file names the computer "phobos"; use the name chosen in the installer.
sed -i "s/^127\.0\.1\.1 .*/127.0.1.1 $(cat /etc/hostname)/" /etc/hosts

# With an encrypted disk the boot image contains the key. Only root may read it.
echo "UMASK=0077" > /etc/initramfs-tools/conf.d/phobos-umask
