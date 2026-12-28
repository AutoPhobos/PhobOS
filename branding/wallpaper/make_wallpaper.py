#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Render the desktop wallpaper in both sizes; needs numpy and Pillow.

Same view as branding/src/render.py. 16:10, 4:3 and 21:9 screens crop the
picture, so the wordmark stays at least 13 % away from every edge.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "src"))

from PIL import Image  # noqa: E402
from render import with_wordmark  # noqa: E402
from scene import encode, scene  # noqa: E402

big = Image.fromarray(encode(scene(3840, 2160)))
big = with_wordmark(big, 540, 1690, 84)
small = big.resize((1920, 1080), Image.LANCZOS)
target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
big.save(target / "phobos-3840x2160.jpg", quality=92, subsampling=0, optimize=True, progressive=True)
small.save(target / "phobos-1920x1080.jpg", quality=93, subsampling=0, optimize=True, progressive=True)
