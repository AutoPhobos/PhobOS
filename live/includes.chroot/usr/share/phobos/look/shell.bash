# SPDX-License-Identifier: GPL-3.0-or-later
# shellcheck shell=bash
# The PhobOS look for bash, loaded at the end of ~/.bashrc.
# shellcheck source=/dev/null
. /usr/share/phobos/look/shell-common.sh
if [ "$TERM" != linux ] && command -v starship >/dev/null; then
    eval "$(starship init bash)"
fi
command -v fzf >/dev/null && eval "$(fzf --bash)"
