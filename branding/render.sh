#!/bin/sh
# Regenerate every PhobOS image from its source. The output is deterministic.
# Needs rsvg-convert (librsvg2-bin) and python3 with numpy and Pillow. Set
# PYTHON to use another interpreter, or name single steps: render.sh icons grub
# Steps: icons xfwm4 isolinux plymouth grub calamares wallpaper
set -eu
here=$(cd "$(dirname "$0")" && pwd)
export PYTHONDONTWRITEBYTECODE=1
py=${PYTHON:-python3}
command -v rsvg-convert >/dev/null || { echo "rsvg-convert is missing (librsvg2-bin)" >&2; exit 1; }
"$py" -c 'import numpy, PIL' || { echo "python3 needs numpy and Pillow" >&2; exit 1; }
"$py" "$here/src/make_logo.py"
exec "$py" "$here/src/render.py" "$@"
