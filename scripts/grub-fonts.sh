#!/bin/bash
# Creates the fonts of the GRUB theme in the folder $1. GRUB has its own font
# format, so they are made from the DejaVu fonts at build time.
set -euo pipefail
source=/usr/share/fonts/truetype/dejavu
grub-mkfont -s 18 -o "$1/dejavu-sans-18.pf2" "$source/DejaVuSans.ttf"
grub-mkfont -s 14 -o "$1/dejavu-sans-14.pf2" "$source/DejaVuSans.ttf"
grub-mkfont -s 14 -o "$1/dejavu-sans-mono-14.pf2" "$source/DejaVuSansMono.ttf"
