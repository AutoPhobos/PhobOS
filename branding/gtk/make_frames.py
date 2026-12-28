#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Draw the window frames for Xfce and the terminal logo.

Writes phobos/xfwm4 (normal screens), phobos-hidpi/xfwm4 (twice the size, for
4K screens) and the logo that fastfetch shows. Needs Pillow; run it from any
folder.
"""

import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PALETTE = json.loads((ROOT / "palette.json").read_text())
LOOK = ROOT.parent / "live/includes.chroot/usr/share/phobos/look"

SS = 8                      # supersampling
TITLE, WIDTH = 32, 46       # height of the title bar, width of a button
RADIUS = 10                 # must match corner-radius in the picom settings
CLOSE_HOVER, CLOSE_PRESSED = "#C42F1B", "#98230F"

THEMERC = """# PhobOS window frames. The images are made by branding/gtk/make_frames.py.
active_text_color=#F1E6DE
inactive_text_color=#A08C82
title_shadow_active=false
title_shadow_inactive=false
full_width_title=true
title_alignment=left
title_horizontal_offset={offset}
button_layout=O|HMC
button_offset=0
button_spacing=0
maximized_offset=0
show_app_icon=true
shadow_opacity=55
shadow_delta_y=-4
shadow_delta_width=4
shadow_delta_height=4
"""


def rgb(name):
    value = PALETTE.get(name, name)
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def frames(folder, scale):
    """All images of one theme; scale is 1 or 2."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    unit = SS * scale

    def save(img, name):
        size = (img.width // SS, img.height // SS)
        img.resize(size, Image.BOX).save(folder / f"{name}.png", optimize=True)

    states = (("active", "basalt", "crater", "sand"), ("inactive", "#0F0B0A", "regolith", "#8F7C72"))
    for state, bar, edge, ink in states:
        def strip(width, height, sides=""):
            img = Image.new("RGB", (width * unit, height * unit), rgb(bar))
            draw = ImageDraw.Draw(img)
            # The line stays one pixel wide on every screen.
            right, bottom, line = img.width - 1, img.height - 1, SS - 1
            boxes = {"t": (0, 0, right, line), "l": (0, 0, line, bottom),
                     "r": (right - line, 0, right, bottom), "b": (0, bottom - line, right, bottom)}
            for side in sides:
                draw.rectangle(boxes[side], fill=rgb(edge))
            return img

        def corner(left):
            """The edge line follows the round corner that picom cuts out."""
            img = strip(RADIUS, TITLE)
            draw = ImageDraw.Draw(img)
            size = 2 * RADIUS * unit
            x = 0 if left else img.width - size
            draw.rectangle((0, 0, img.width, RADIUS * unit), fill=rgb(edge))
            draw.rounded_rectangle((x + SS, SS, x + size - SS - 1, size * 3), RADIUS * unit - SS, fill=rgb(bar))
            side = 0 if left else img.width - SS
            draw.rectangle((side, RADIUS * unit, side + SS - 1, img.height), fill=rgb(edge))
            return img

        for i in range(1, 6):
            save(strip(4, TITLE, "t"), f"title-{i}-{state}")
        save(corner(True), f"top-left-{state}")
        save(corner(False), f"top-right-{state}")
        save(Image.new("RGB", (SS, 4 * SS), rgb(edge)), f"left-{state}")
        save(Image.new("RGB", (SS, 4 * SS), rgb(edge)), f"right-{state}")
        save(Image.new("RGB", (4 * SS, SS), rgb(edge)), f"bottom-{state}")
        save(Image.new("RGB", (4 * SS, SS), rgb(edge)), f"bottom-left-{state}")
        save(Image.new("RGB", (4 * SS, SS), rgb(edge)), f"bottom-right-{state}")

        def button(kind, color, fill=None):
            img = strip(WIDTH, TITLE, "" if fill else "t")
            draw = ImageDraw.Draw(img)
            if fill:
                draw.rectangle((0, 0, img.width, img.height), fill=rgb(fill))
            # 10 px symbols with lines of one pixel, like modern flat desktops.
            x, y, r = img.width / 2, img.height / 2 + unit / 2, 5 * unit
            pen, box = rgb(color), (x - r, y - r, x + r - 1, y + r - 1)
            if kind == "close":
                draw.line((x - r, y - r, x + r, y + r), fill=pen, width=round(1.15 * unit))
                draw.line((x - r, y + r, x + r, y - r), fill=pen, width=round(1.15 * unit))
            elif kind == "hide":
                draw.rectangle((x - r, y, x + r - 1, y + unit - 1), fill=pen)
            elif kind == "maximize":
                draw.rounded_rectangle(box, 1.5 * unit, outline=pen, width=unit)
            else:
                shift = 2 * unit
                draw.rounded_rectangle((box[0] + shift, box[1], box[2], box[3] - shift), 1.5 * unit, outline=pen, width=unit)
                draw.rounded_rectangle((box[0], box[1] + shift, box[2] - shift, box[3]), 1.5 * unit,
                                       outline=pen, width=unit, fill=rgb(fill or bar))
            return img

        for kind in ("close", "hide", "maximize", "maximize-toggled"):
            save(button(kind, ink), f"{kind}-{state}")
            if state == "active":
                hover, pressed = (CLOSE_HOVER, CLOSE_PRESSED) if kind == "close" else ("regolith", "crater")
                save(button(kind, "#FFFFFF", hover), f"{kind}-prelight")
                save(button(kind, "#FFFFFF", pressed), f"{kind}-pressed")
        # xfwm4 draws the program's icon on this one, as large as its short side.
        menu = strip(32, 18)
        save(menu, f"menu-{state}")
        if state == "active":
            save(menu, "menu-pressed")
    (folder / "themerc").write_text(THEMERC.format(offset=2 * scale))


def terminal_logo(columns=34):
    """The logo as text: every character cell shows two coloured pixels."""
    src = Image.open(ROOT / "logo/phobos-logo-512.png").convert("RGBA")
    src = src.crop(src.getbbox())
    rows = round(columns * src.height / src.width / 2)
    small = src.resize((columns, rows * 2), Image.LANCZOS)
    lines = []
    for y in range(0, rows * 2, 2):
        line = ""
        for x in range(columns):
            top, low = small.getpixel((x, y)), small.getpixel((x, y + 1))
            fore, back = "\033[38;2;{};{};{}m", "\033[48;2;{};{};{}m"
            if top[3] > 127 and low[3] > 127:
                line += fore.format(*top[:3]) + back.format(*low[:3]) + "▀\033[0m"
            elif top[3] > 127:
                line += fore.format(*top[:3]) + "▀\033[0m"
            elif low[3] > 127:
                line += fore.format(*low[:3]) + "▄\033[0m"
            else:
                line += " "
        lines.append(line)
    (LOOK / "logo.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"logo.txt {columns}x{rows}")


if __name__ == "__main__":
    frames(HERE / "phobos/xfwm4", 1)
    frames(HERE / "phobos-hidpi/xfwm4", 2)
    terminal_logo()
