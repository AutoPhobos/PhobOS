#!/bin/sh
# Runs inside the freshly installed system, before its first boot.
# The live user never gets here: it only exists in the live system's memory.
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get purge -y live-boot live-boot-initramfs-tools live-config live-config-systemd calamares
rm -f /usr/share/applications/phobos-install.desktop /etc/xdg/autostart/phobos-installer-icon.desktop
rm -rf /etc/calamares /usr/share/phobos/installer
