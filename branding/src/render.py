#!/usr/bin/env python3
"""Render every PhobOS image from the SVG sources and the scene code."""
import io
import subprocess

import numpy as np
from PIL import Image, ImageDraw

from scene import PALETTE, ROOT, encode, moon, scene, smooth

SS = 4                                  # supersampling for flat shapes


def color(name, alpha=1.0):
    h = PALETTE[name]
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) + (round(alpha * 255),)


def svg(name, **size):
    opt = [f"--{k}={v}" for k, v in size.items()]
    data = subprocess.run(["rsvg-convert", *opt, str(ROOT / "logo" / name)], check=True, capture_output=True).stdout
    return Image.open(io.BytesIO(data)).convert("RGBA")


def save(img, path, **opt):
    out = ROOT / path
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix == ".png":
        img.save(out, optimize=True)
    else:
        img.convert("RGB").save(out, optimize=True, progressive=True, **opt)
    print(f"{out.relative_to(ROOT)}  {img.width}x{img.height}  {out.stat().st_size // 1024} KB", flush=True)


def shape(w, h, draw):
    """Antialiased flat shape; draw(d, s) paints at s times the size."""
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    draw(ImageDraw.Draw(img), SS)
    return img.resize((w, h), Image.BOX)


def with_wordmark(img, x, y, height):
    """Paste the wordmark; x is the left edge, or the right edge if negative."""
    mark = svg("phobos-wordmark.svg", height=height)
    img = img.convert("RGBA")
    img.alpha_composite(mark, (x if x >= 0 else img.width + x - mark.width, y))
    return img.convert("RGB")


def icons():
    for s in (16, 22, 24, 32, 48, 64, 128, 256, 512):
        src = "phobos-logo-small.svg" if s <= 24 else "phobos-logo.svg"
        save(svg(src, width=s, height=s), f"logo/phobos-logo-{s}.png")
    save(svg("phobos-wordmark.svg", height=148), "logo/phobos-wordmark.png")
    save(svg("phobos-wordmark-dark.svg", height=148), "logo/phobos-wordmark-dark.png")


def wallpaper():
    big = Image.fromarray(encode(scene(3840, 2160)))
    small = big.resize((1920, 1080), Image.LANCZOS)
    save(with_wordmark(big, -150, 1948, 76), "wallpaper/phobos-3840x2160.jpg", quality=94, subsampling=0)
    save(with_wordmark(small, -75, 974, 38), "wallpaper/phobos-1920x1080.jpg", quality=93, subsampling=0)
    # Login: the same view, darker on the left where the login box sits.
    a = np.asarray(small, np.float32)
    x = np.linspace(0, 1, 1920, dtype=np.float32)[None, :, None]
    dark = Image.fromarray((a * (.55 + .25 * smooth(.35, .75, x))).round().astype(np.uint8))
    save(with_wordmark(dark, 258, 214, 84), "lightdm/login.jpg", quality=90, subsampling=0)


def grub():
    img = scene(1920, 1080, moon_at=(1.36, .47), moon_size=.60, planet=(1.6, 2.62, 1.70), stars=.6, dim=.8)
    save(Image.fromarray(encode(img)), "grub/phobos/background.png")
    save(svg("phobos-wordmark.svg", height=84), "grub/phobos/wordmark.png")
    solid = Image.new("RGB", (8, 8), color("rust_deep")[:3])
    save(solid, "grub/phobos/select_c.png")
    save(solid, "grub/phobos/select_e.png")
    edge = Image.new("RGB", (16, 8), color("rust_deep")[:3])   # its width also insets the text
    edge.paste(color("dust")[:3], (0, 0, 4, 8))
    save(edge, "grub/phobos/select_w.png")
    save(Image.new("RGB", (4, 8), color("ash")[:3]), "grub/phobos/scroll_c.png")


def isolinux():
    # Picture on top, fading to a calm field for the menu text.
    img = scene(640, 480, moon_at=(1.045, .235), moon_size=.37, planet=(.90, 2.36, 1.74), stars=.25)
    y = np.linspace(0, 1, 480, dtype=np.float32)[:, None, None]
    img *= 1 - .86 * smooth(.34, .62, y)
    save(with_wordmark(Image.fromarray(encode(img)), 36, 76, 72), "isolinux/splash.png")


def plymouth():
    col, a = moon(400, scale=.80, samples=3)
    straight = col / np.maximum(a, 1e-3)[..., None]
    out = np.dstack([encode(straight), np.round(a * 255).astype(np.uint8)])
    save(Image.fromarray(out, "RGBA"), "plymouth/phobos/moon.png")
    save(svg("phobos-wordmark.svg", height=72), "plymouth/phobos/wordmark.png")
    save(shape(280, 3, lambda d, s: d.rounded_rectangle((0, 0, 280 * s - 1, 3 * s - 1), 1.5 * s, fill=color("crater"))),
         "plymouth/phobos/track.png")
    save(shape(280, 3, lambda d, s: d.rounded_rectangle((0, 0, 280 * s - 1, 3 * s - 1), 1.5 * s, fill=color("ember"))),
         "plymouth/phobos/fill.png")
    # A soft point of light that orbits the moon.
    yy, xx = np.mgrid[0:21, 0:21] - 10.0
    r = np.hypot(xx, yy)
    alpha = np.clip(np.exp(-(r / 2.1) ** 2) + .32 * np.exp(-(r / 5) ** 2), 0, 1) * smooth(10.5, 7, r)
    spark = np.empty((21, 21, 4), np.uint8)
    spark[..., :3] = color("haze")[:3]
    spark[..., 3] = np.round(alpha * 255)
    save(Image.fromarray(spark, "RGBA"), "plymouth/phobos/spark.png")
    save(shape(340, 44, lambda d, s: d.rounded_rectangle((s, s, 339 * s, 43 * s), 6 * s, fill=color("basalt"),
                                                         outline=color("ember"), width=int(1.5 * s))),
         "plymouth/phobos/entry.png")
    save(shape(10, 10, lambda d, s: d.ellipse((s, s, 9 * s, 9 * s), fill=color("dust"))), "plymouth/phobos/bullet.png")


def calamares():
    save(svg("phobos-logo.svg", width=256, height=256), "calamares/phobos/logo.png")
    save(svg("phobos-logo.svg", width=64, height=64), "calamares/phobos/icon.png")
    # Welcome banner and three slides: wide view, surface, planet.
    img = scene(960, 320, moon_at=(2.42, .47), moon_size=.95, planet=(2.3, 4.3, 3.45), stars=.16)
    save(with_wordmark(Image.fromarray(encode(img)), 56, 108, 100), "calamares/phobos/welcome.png")
    views = {
        "slide1.jpg": dict(moon_at=(1.30, .46), moon_size=.62, planet=(1.5, 2.5, 1.66), stars=.4),
        "slide2.jpg": dict(moon_at=(1.42, .80), moon_size=1.65, planet=(-1.0, 6.0, 2.0), stars=.4),
        "slide3.jpg": dict(moon_at=(1.46, .25), moon_size=.17, planet=(1.25, 1.95, 1.42), stars=.45),
    }
    for name, view in views.items():
        save(Image.fromarray(encode(scene(1280, 720, **view))), f"calamares/phobos/{name}", quality=88)


def xfwm4():
    """Flat window frames for Xfce: a title bar, thin borders, four buttons."""
    base = "gtk/phobos/xfwm4/"
    H, B = 30, 22                       # title height, button width
    for state, bar, edge, ink in (("active", "regolith", "rust", "sand"), ("inactive", "basalt", "crater", "ash")):
        def strip(w, h, top=False, sides=""):
            img = Image.new("RGB", (w, h), color(bar)[:3])
            d = ImageDraw.Draw(img)
            if top:
                d.line((0, 0, w, 0), fill=color(edge)[:3])
            if "l" in sides:
                d.line((0, 0, 0, h), fill=color(edge)[:3])
            if "r" in sides:
                d.line((w - 1, 0, w - 1, h), fill=color(edge)[:3])
            if "b" in sides:
                d.line((0, h - 1, w, h - 1), fill=color(edge)[:3])
            return img

        for i in range(1, 6):
            save(strip(4, H, True), f"{base}title-{i}-{state}.png")
        save(strip(6, H, True, "l"), f"{base}top-left-{state}.png")
        save(strip(6, H, True, "r"), f"{base}top-right-{state}.png")
        save(strip(2, 4, sides="l"), f"{base}left-{state}.png")
        save(strip(2, 4, sides="r"), f"{base}right-{state}.png")
        save(strip(4, 2, sides="b"), f"{base}bottom-{state}.png")
        save(strip(6, 2, sides="lb"), f"{base}bottom-left-{state}.png")
        save(strip(6, 2, sides="rb"), f"{base}bottom-right-{state}.png")

        def button(kind, fg, bg=None):
            def draw(d, s):
                cx, cy, r, w = B * s / 2, H * s / 2 + s / 2, 4.5 * s, int(1.5 * s)
                if bg:
                    d.rounded_rectangle((s, cy - 10 * s, (B - 1) * s, cy + 10 * s), 4 * s, fill=color(bg))
                f = color(fg)
                if kind == "close":
                    d.line((cx - r, cy - r, cx + r, cy + r), fill=f, width=w)
                    d.line((cx - r, cy + r, cx + r, cy - r), fill=f, width=w)
                elif kind == "hide":
                    d.line((cx - r, cy + r, cx + r, cy + r), fill=f, width=w)
                elif kind == "maximize":
                    d.rectangle((cx - r, cy - r, cx + r, cy + r), outline=f, width=w)
                elif kind == "maximize-toggled":
                    d.rectangle((cx - r, cy - r * .5, cx + r * .5, cy + r), outline=f, width=w)
                    d.line((cx - r * .4, cy - r, cx + r, cy - r, cx + r, cy + r * .4), fill=f, width=w)
            img = strip(B, H, True).convert("RGBA")
            img.alpha_composite(shape(B, H, draw))
            return img.convert("RGB")

        for kind in ("close", "hide", "maximize", "maximize-toggled"):
            save(button(kind, ink), f"{base}{kind}-{state}.png")
            if state == "active":
                hover = "rust" if kind == "close" else "crater"
                save(button(kind, "sand", hover), f"{base}{kind}-prelight.png")
                save(button(kind, "sand", "rust_deep"), f"{base}{kind}-pressed.png")


if __name__ == "__main__":
    import sys
    steps = [icons, xfwm4, isolinux, plymouth, grub, calamares, wallpaper]
    for step in steps:
        if len(sys.argv) < 2 or step.__name__ in sys.argv[1:]:
            step()
