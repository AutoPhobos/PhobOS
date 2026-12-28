#!/bin/sh
# Debian's signed GRUB always reads its settings from EFI/debian, no matter
# which folder it is started from. Put a copy there, so PhobOS also starts with
# Secure Boot switched on. Runs last, so it removes the installer files too.
set -e
if [ -f /boot/efi/EFI/phobos/grub.cfg ]; then
    mkdir -p /boot/efi/EFI/debian
    cp /boot/efi/EFI/phobos/grub.cfg /boot/efi/EFI/debian/grub.cfg
fi
rm -rf /usr/share/phobos/installer
