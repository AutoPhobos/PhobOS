# SPDX-License-Identifier: GPL-3.0-or-later
# shellcheck shell=sh
# Installed as /etc/X11/Xsession.d/56phobos-look. Picks the Xfce defaults that
# fit this computer: a taskbar without a battery where there is none, and larger
# sizes on dense screens. These are only defaults; what the user sets wins.
phobos_find_defaults() {
    look=/usr/share/phobos/look/defaults
    if ! ls /sys/class/power_supply/BAT* >/dev/null 2>&1; then
        printf '%s/no-battery:' "$look"
    fi
    # "1920 1080 344": the pixels of the main screen and its width in millimetres
    screen=$(xrandr --current 2>/dev/null | grep ' connected' | sort -k3,3r |
        sed -n 's/.* \([0-9]*\)x\([0-9]*\)+[0-9]*+[0-9]*\(.* \([0-9]*\)mm x.*\)\?.*/\1 \2 \4/p' | head -n 1)
    # shellcheck disable=SC2086  # three words
    set -- ${screen:-0 0} 0
    if [ "$1" -ge 3200 ] && [ "$2" -ge 1700 ]; then
        printf '%s/hidpi:' "$look"
    elif [ "$1" -ge 2400 ] && [ "$3" -gt 0 ] && [ $(($1 * 254 / $3)) -gt 1700 ]; then
        printf '%s/dense:' "$look"
    fi
}
XDG_CONFIG_DIRS="$(phobos_find_defaults)${XDG_CONFIG_DIRS:-/etc/xdg}"
export XDG_CONFIG_DIRS
unset -f phobos_find_defaults
# Without a graphics driver GTK 4 programs start faster and draw more reliably
# when they do not go through OpenGL.
if ! ls /dev/dri/renderD* >/dev/null 2>&1; then
    export GSK_RENDERER=cairo
fi
