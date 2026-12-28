#!/bin/sh
# Regenerate every PhobOS image from its source. The output is deterministic.
# Needs rsvg-convert (librsvg2-bin) and python3 with numpy and Pillow. Set
# PYTHON to use another interpreter, or name single steps: render.sh icons grub
# Steps: icons isolinux plymouth grub calamares. Without a step, the window frames
# and the wallpaper are drawn too.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
export PYTHONDONTWRITEBYTECODE=1
py=${PYTHON:-python3}
command -v rsvg-convert >/dev/null || { echo "rsvg-convert is missing (librsvg2-bin)" >&2; exit 1; }
"$py" -c 'import numpy, PIL' || { echo "python3 needs numpy and Pillow" >&2; exit 1; }
"$py" "$here/src/make_logo.py"
if [ $# -eq 0 ]; then
    "$py" "$here/gtk/make_frames.py"
    "$py" "$here/wallpaper/make_wallpaper.py"
fi
exec "$py" "$here/src/render.py" "$@"
