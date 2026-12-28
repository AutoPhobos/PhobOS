"""Procedural renderer for the PhobOS artwork.

Everything is computed: Phobos is a ray-marched height field with craters and
grooves, Mars is a noise-shaded sphere with a thin atmosphere, the stars are
random points. Fixed seeds make the output identical on every run.
Axes: x right, y up, z towards the viewer. Lengths are fractions of the image
height. Colours are linear light until `encode`.
"""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
PALETTE = json.loads((ROOT / "palette.json").read_text())
F = np.float32
SUN = np.array([0.76, 0.42, 0.50], F)
SUN /= np.linalg.norm(SUN)
SUN_COLOR = np.array([1.0, 0.93, 0.84], F)


def rgb(name):
    """Palette colour as linear RGB."""
    v = np.array([int(PALETTE[name][i:i + 2], 16) for i in (1, 3, 5)], F) / 255
    return np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4).astype(F)


def encode(img, seed=1):
    """Filmic shoulder, sRGB curve and a fine dither against banding."""
    img = np.maximum(img, 0)
    img = np.where(img < .5, img, .5 + .5 * (1 - np.exp(-(img - .5) / .5)))
    s = np.where(img <= .0031308, img * 12.92, 1.055 * np.power(img, 1 / 2.4, dtype=F) - .055)
    noise = np.random.default_rng(seed).random(s.shape[:2], F)[..., None] - .5
    return np.clip(s * 255 + noise + .5, 0, 255).astype(np.uint8)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# --- noise ---------------------------------------------------------------
@lru_cache(None)
def _lattice(seed):
    g = np.random.default_rng(seed).normal(size=(64 ** 3, 3)).astype(F)
    return g / np.linalg.norm(g, axis=1, keepdims=True)


POOL = ThreadPoolExecutor(os.cpu_count())


def noise(p, seed):
    """Gradient noise, about -0.7..0.7, for points p of shape (n, 3)."""
    _lattice(seed)
    parts = np.array_split(p, len(p) // 100000 + 1)
    return np.concatenate(list(POOL.map(lambda q: _noise(q, seed), parts)))


def _noise(p, seed):
    grad = _lattice(seed)
    i = np.floor(p).astype(np.int32)
    f = (p - i).astype(F)
    u = f * f * f * (f * (f * 6 - 15) + 10)
    out = np.zeros(len(p), F)
    for c in range(8):
        o = np.array([c & 1, c >> 1 & 1, c >> 2], np.int32)
        j = (i + o) & 63
        g = grad[(j[:, 0] * 64 + j[:, 1]) * 64 + j[:, 2]]
        w = np.where(o, u, 1 - u)
        out += w[:, 0] * w[:, 1] * w[:, 2] * np.einsum("ij,ij->i", g, f - o.astype(F))
    return out


def fbm(p, seed, octaves, gain=.5, start=1.0):
    out, amp, freq = np.zeros(len(p), F), 1.0, start
    for k in range(octaves):
        out += amp * noise(p * freq + 7.3 * k, seed + k)
        amp *= gain
        freq *= 2.03
    return out


# --- Phobos --------------------------------------------------------------
MAP_HALF = 1.80       # the map is a Lambert azimuthal projection around +z


def _unmap(X, Y):
    q = np.minimum(X * X + Y * Y, 3.99)
    k = np.sqrt(1 - q / 4)
    return np.stack([X * k, Y * k, 1 - q / 2], -1).astype(F)


def _crater(x, depth, floor=.62):
    """Height profile over distance x in crater radii."""
    v = 1 - x * x                                   # soft-clipped parabola
    bowl = -(v * floor) / (np.abs(v) ** 2.5 + floor ** 2.5) ** .4
    inner = np.where(x < 1, bowl, 0) * depth
    rim = np.where(x < 1, np.exp(-((1 - x) / .16) ** 2), np.exp(-(np.maximum(x - 1, 0) / .38) ** 1.4))
    return inner + .24 * depth * rim


@lru_cache(None)
def moon_maps(n):
    """Radius, normal, albedo and cavity maps of the body."""
    ax = (np.arange(n, dtype=F) + .5) / n * 2 * MAP_HALF - MAP_HALF
    d = _unmap(*np.meshgrid(ax, ax)).reshape(-1, 3)
    # Irregular body: stretched ellipsoid plus broad lumps.
    tilt = np.deg2rad(24)
    c, s = np.cos(tilt), np.sin(tilt)
    e = np.stack([d[:, 0] * c + d[:, 1] * s, -d[:, 0] * s + d[:, 1] * c, d[:, 2]], -1)
    base = 1 / np.sqrt((e[:, 0] / 1.24) ** 2 + (e[:, 1] / .92) ** 2 + (e[:, 2] / .98) ** 2)
    base += .17 * noise(d * 1.15 + 3.1, 11) + .11 * noise(d * 2.3 + 1.7, 12)
    h = np.zeros(n * n, F)
    stick = np.array([-.50, .26, .82], F)
    stick /= np.linalg.norm(stick)
    warp = .11 * fbm(d, 21, 3, .45, 2.6)
    x = np.linalg.norm(d - stick, axis=1) / .47 + warp
    h += _crater(x, .200, .82)
    stick_d = x
    # Grooves: families of nearly parallel furrows, strongest near Stickney.
    fade = smooth(1.0, 1.25, x) * smooth(3.4, 1.5, x)
    g = np.zeros(n * n, F)
    for nv, freq, seed, amp in (((.18, .93, -.3), 13, 31, 1), ((-.30, .90, .3), 17, 32, .45)):
        nv = np.array(nv, F) / np.linalg.norm(nv)
        ph = d @ nv * freq + .9 * noise(d * 2.1, seed) + .16 * noise(d * 9, seed + 2)
        k = np.abs(ph - np.round(ph)) * 2
        g += amp * np.exp(-(k / .24) ** 2) * smooth(-.02, .34, noise(d * 3.4 + 9, seed + 5))
    h -= .0100 * g * fade
    h += .030 * fbm(d, 41, 3, .5, 4.0) * smooth(.6, 1.1, x)
    h = h.reshape(n, n)
    dm = d.reshape(n, n, 3)
    # Craters: many small, few large (power law), older ones shallower.
    rng = np.random.default_rng(77)
    count = 4200
    z = rng.uniform(-.55, 1, count)
    a = rng.uniform(0, 2 * np.pi, count)
    size = np.clip(.0080 * rng.random(count) ** (-1 / 1.65), 0, .17)
    fresh = rng.uniform(.2, 1, count) ** 1.5
    fixed = [((.40, -.28, .87), .185, .85), ((.62, .33, .71), .115, .9), ((-.22, -.52, .83), .145, .75),
             ((-.72, -.22, .66), .100, .8), ((.10, .72, .69), .105, .7), ((-.42, .12, .90), .075, .6)]
    todo = [(np.array(p, F) / np.linalg.norm(p), r, f) for p, r, f in fixed]
    order = np.argsort(-size)
    for i in order:
        q = np.sqrt(1 - z[i] ** 2)
        todo.append((np.array([q * np.cos(a[i]), q * np.sin(a[i]), z[i]], F), size[i], fresh[i]))
    wm = (warp * .9).reshape(n, n)
    for p, r, f in todo:
        k = np.sqrt(2 / (1 + p[2]))
        cx, cy = ((p[:2] * k + MAP_HALF) / (2 * MAP_HALF) * n)
        w = int(r * 2.4 * 1.5 / (2 * MAP_HALF) * n) + 2
        x0, x1 = max(int(cx) - w, 0), min(int(cx) + w, n)
        y0, y1 = max(int(cy) - w, 0), min(int(cy) + w, n)
        if x0 >= x1 or y0 >= y1:
            continue
        t = np.linalg.norm(dm[y0:y1, x0:x1] - p, axis=-1) / r + wm[y0:y1, x0:x1]
        old = h[y0:y1, x0:x1]
        # New bowls partly wipe out what was there before.
        level = float(old[old.shape[0] // 2, old.shape[1] // 2])
        keep = smooth(.55, 1.1, t)
        h[y0:y1, x0:x1] = level + (old - level) * (.55 + .45 * keep) + _crater(t, .30 * r * f) * smooth(2.4, 1.7, t)
    flat = h.reshape(-1)
    flat += .0042 * fbm(d, 51, 5, .58, 22.0)
    radius = (base + flat).reshape(n, n).astype(F)
    # Exact normals from the surface positions.
    pos = dm * radius[..., None]
    du = np.gradient(pos, axis=1)
    dv = np.gradient(pos, axis=0)
    nm = np.cross(du, dv)
    nm /= np.linalg.norm(nm, axis=-1, keepdims=True) + 1e-12
    # Cavity: how far the ground lies below its blurred surroundings.
    cav = np.zeros((n, n), F)
    for sig, w in ((.012, .5), (.05, .5)):
        diff = h - _blur(h, sig / (2 * MAP_HALF) * n)
        cav += w * diff / (sig * .35)
    # Albedo: rusty regolith, paler dust on rims and around Stickney.
    m = .5 + .9 * fbm(d, 61, 5, .55, 2.2)
    dusty = np.clip(m + .55 * smooth(1.9, .9, stick_d) * smooth(.75, 1.0, stick_d), 0, 1).reshape(n, n)
    dusty = np.clip(dusty * .75 + .22 * np.clip(cav, -1, 1.5), 0, 1)[..., None]
    alb = rgb("rust") * .50 * (1 - dusty) + (rgb("dust") * .62 + rgb("ember") * .18) * dusty
    grey = alb.mean(-1, keepdims=True)
    alb = alb * .90 + grey * .10
    return radius, nm.astype(F), alb.astype(F), cav


def _blur(img, sigma):
    """Three box blurs, close to a Gaussian."""
    r = max(int(round(sigma)), 1)
    for _ in range(3):
        for axis in (0, 1):
            pad = [(r + 1, r) if a == axis else (0, 0) for a in range(img.ndim)]
            c = np.cumsum(np.pad(img, pad, "edge"), axis=axis, dtype=np.float64)
            hi = np.take(c, range(2 * r + 1, c.shape[axis]), axis=axis)
            lo = np.take(c, range(0, c.shape[axis] - 2 * r - 1), axis=axis)
            img = ((hi - lo) / (2 * r + 1)).astype(F)
    return img


def _sample(maps, p):
    """Bilinear lookup of maps in the direction of the points p."""
    n = maps[0].shape[0]
    ln = np.sqrt(np.einsum("ij,ij->i", p, p))
    k = np.sqrt(2 / np.maximum(1 + p[:, 2] / ln, 1e-3)) / ln
    s = n / (2 * MAP_HALF)
    x = np.clip((p[:, 0] * k + MAP_HALF) * s - .5, 0, n - 1.001).astype(F)
    y = np.clip((p[:, 1] * k + MAP_HALF) * s - .5, 0, n - 1.001).astype(F)
    xi, yi = x.astype(np.int32), y.astype(np.int32)
    fx, fy = x - xi, y - yi
    idx = yi * n + xi
    out = []
    for m in maps:
        v = m.reshape(n * n, -1)
        a, b = fx[:, None], fy[:, None]
        r = (v[idx] * (1 - a) + v[idx + 1] * a) * (1 - b) + (v[idx + n] * (1 - a) + v[idx + n + 1] * a) * b
        out.append(r[:, 0] if m.ndim == 2 else r)
    return ln, out


def moon(size, scale=.80, samples=2, shine=1.0, roll=0.0):
    """Render Phobos into a size x size square: premultiplied RGB and alpha.

    `scale` is the half-width of the view in body radii, inverted: the body
    radius covers scale * size / 2 pixels. `roll` turns the picture (degrees)
    while the sun stays where it is.
    """
    maps = moon_maps(4096 if size > 700 else 2048)
    m = size * samples
    ax = ((np.arange(m, dtype=F) + .5) / m * 2 - 1) / scale
    X, Y = np.meshgrid(ax, -ax)
    keep = np.flatnonzero((X * X + Y * Y).ravel() < 1.5 ** 2)
    c, s = np.cos(np.deg2rad(roll)), np.sin(np.deg2rad(roll))

    def turn(v):
        return np.array([v[0] * c + v[1] * s, -v[0] * s + v[1] * c, v[2]], F)

    sun, up = turn(SUN), turn(np.array([0, 1, 0], F))
    out = np.zeros((m * m, 4), F)
    for part in np.array_split(keep, max(len(keep) // 1500000, 1)):
        x, y = X.ravel()[part], Y.ravel()[part]
        p = np.stack([x * c + y * s, -x * s + y * c, np.full(len(x), 1.35, F)], -1)
        live = np.arange(len(p))
        hit = np.zeros(len(p), bool)
        for _ in range(180):
            ln, (r,) = _sample(maps[:1], p[live])
            gap = ln - r
            done = gap < 4e-4
            hit[live[done]] = True
            p[live, 2] -= np.where(done, 0, np.maximum(gap * .30, 2e-4))
            live = live[~done & (p[live, 2] > -.45)]
            if not len(live):
                break
        sel = np.flatnonzero(hit)
        q = p[sel]
        for _ in range(12):             # climb out again after an overshoot
            ln, (r,) = _sample(maps[:1], q)
            q[:, 2] += np.where(ln < r - 1e-3, (r - ln) * .5, 0)
        _, (_, nm, alb, cav) = _sample(maps, q)
        nm /= np.linalg.norm(nm, axis=1, keepdims=True)
        mu0, mu = nm @ sun, np.clip(nm[:, 2], .02, 1)
        # Shadows, softened by how closely the ray passes the ground.
        lit = np.ones(len(q), F)
        act = np.flatnonzero(mu0 > 0)
        t = np.full(len(act), .006, F)
        o = q[act] + nm[act] * .003
        for _ in range(60):
            ln, (r,) = _sample(maps[:1], o + sun * t[:, None])
            gap = ln - r
            lit[act] = np.minimum(lit[act], np.clip(gap / t * 26 + .5, 0, 1))
            t += np.clip(gap * .7, .004, .08)
        lit = lit * smooth(-.02, .06, mu0)
        mu0 = np.clip(mu0, 0, 1)
        # Dusty surfaces keep their brightness towards the limb.
        phase = .45 * (2 * mu0 / (mu0 + mu + 1e-3)) + .55 * mu0
        occ = np.clip(1 + .32 * np.clip(cav, -2, .8), .3, 1.3)
        glow = np.clip(-(nm @ up) * .75 + .25, 0, 1) ** 1.5 * shine
        col = alb * ((phase * lit * 1.62)[:, None] * SUN_COLOR
                     + (glow * .22)[:, None] * rgb("ember")
                     + .006 * rgb("dust")) * occ[:, None]
        out[part[sel], :3] = col
        out[part[sel], 3] = 1
    out = out.reshape(size, samples, size, samples, 4).mean((1, 3))
    return out[..., :3], out[..., 3]


# --- Mars and sky ----------------------------------------------------------
def _mars_craters(X, Y, R):
    """Relief shading of impact craters on the visible face of the planet."""
    H, W = X.shape
    out = np.zeros((H, W), F)
    nx, ny = X / R, Y / R
    nz = np.sqrt(np.clip(1 - nx * nx - ny * ny, 0, 1))
    left, top = float(X[0, 0]), float(Y[0, 0])
    rng = np.random.default_rng(303)
    for _ in range(9000):
        c = rng.normal(size=3)
        c = (c / np.linalg.norm(c)).astype(F)
        a = min(.0030 * rng.random() ** (-1 / 1.9), .016)
        depth = rng.uniform(.15, .75)
        px, py = (c[0] * R - left) * H, (top - c[1] * R) * H
        w = int(a * R * H * 1.8) + 2
        x0, x1, y0, y1 = max(int(px) - w, 0), min(int(px) + w, W), max(int(py) - w, 0), min(int(py) + w, H)
        if c[2] < .05 or x0 >= x1 or y0 >= y1:
            continue
        box = (slice(y0, y1), slice(x0, x1))
        v = np.stack([nx[box] - c[0], ny[box] - c[1], nz[box] - c[2]], -1)
        d = np.linalg.norm(v, axis=-1)
        t = d / a
        slope = np.where(t < 1, 1.0 * t ** 2, -.55 * np.exp(-((t - 1) / .3))) * smooth(1.8, 1.4, t)
        out[box] -= depth * slope * (v @ SUN) / (d + 1e-6)
    return np.clip(out, -.8, .9)


def mars(img, cx, cy, R, exposure=1.0):
    """Add the planet: centre and radius in image heights from the top left."""
    H, W = img.shape[:2]
    y, x = np.mgrid[0:H, 0:W].astype(F)
    X, Y = (x + .5) / H - cx, cy - (y + .5) / H
    dist = np.sqrt(X * X + Y * Y)
    alt = dist - R
    ux, uy = X / dist, Y / dist
    mu_edge = ux * SUN[0] + uy * SUN[1]
    day = smooth(-.10, .62, mu_edge)
    # Air above the limb: a thin bright line and a wide faint veil.
    a = np.maximum(alt, 0)
    air = (.55 * np.exp(-a / .0042) + .15 * np.exp(-a / .017) + .030 * np.exp(-a / .070)) * day * exposure
    sky_col = air[..., None] * (rgb("dust") * .8 + rgb("haze") * .25)
    cover = np.clip(-alt * H + .5, 0, 1)[..., None]
    sel = np.flatnonzero((cover[..., 0] > 0).ravel())
    nx, ny = (X.ravel()[sel] / R), (Y.ravel()[sel] / R)
    nz = np.sqrt(np.clip(1 - nx * nx - ny * ny, 0, 1))
    n = np.stack([nx, ny, nz], -1).astype(F)
    s = n * R
    warp = np.stack([fbm(s * 1.3, 101 + 9 * i, 4) for i in range(3)], -1)
    q = s + warp * .24
    land = fbm(q, 131, 8, .56, 1.7)
    streak = fbm(q * np.array([1, 3.2, 1], F), 151, 6, .55, 3.0)
    bump = .95 * fbm(q, 171, 6, .66, 9.0) + _mars_craters(X, Y, R).ravel()[sel]
    t = smooth(-.42, .46, land * 1.15 + streak * .16)[:, None]
    alb = (rgb("rust_deep") * .55) * (1 - t) + (rgb("rust") * .66 + rgb("ember") * .16) * t
    alb = alb + rgb("dust") * .07 * smooth(.2, .7, streak + .3 * land)[:, None]
    alb = alb * np.clip(1 + bump, .25, 1.9)[:, None]
    mu0 = np.clip(n @ SUN, 0, 1)
    light = smooth(.0, .75, mu0) * exposure
    haze = np.exp(-nz / .085) * .42 + np.exp(-nz / .28) * .07
    ground = alb * light[:, None] * SUN_COLOR * .95
    ground += (haze * day.ravel()[sel] * exposure)[:, None] * (rgb("dust") * .8 + rgb("haze") * .1)
    surf = np.zeros((H * W, 3), F)
    surf[sel] = ground
    return (img + sky_col) * (1 - cover) + surf.reshape(H, W, 3) * cover


def sky(W, H, stars=1.0, seed=5):
    """Near-black space with a hint of dust and stars of varied brightness."""
    h2, w2 = max(H // 8, 2), max(W // 8, 2)
    y, x = np.mgrid[0:h2, 0:w2].astype(F)
    p = np.stack([x / h2 * 1.4, y / h2 * 1.4, np.zeros_like(x)], -1).reshape(-1, 3)
    d = smooth(-.25, .75, fbm(p, 201, 5)).reshape(h2, w2)
    from PIL import Image
    d = np.asarray(Image.fromarray(d).resize((W, H), Image.BICUBIC))
    img = rgb("void") * .55 + d[..., None] * (rgb("rust_deep") * .055 + rgb("regolith") * .10)
    rng = np.random.default_rng(seed)
    count = int(1500 * W / H * stars)
    xs, ys = rng.random(count) * W, rng.random(count) * H
    mag = .035 * rng.random(count) ** (-1 / 1.5)
    tint = rng.random(count)
    px = H / 2160
    for sx, sy, b, k in zip(xs, ys, np.minimum(mag, 1.6), tint):
        sig = (.72 + .5 * min(b, 1)) * max(px, .62)
        r = int(sig * 4) + 1
        x0, y0 = int(sx), int(sy)
        ya, yb, xa, xb = max(y0 - r, 0), min(y0 + r + 1, H), max(x0 - r, 0), min(x0 + r + 1, W)
        gy, gx = np.mgrid[ya:yb, xa:xb]
        g = np.exp(-((gx + .5 - sx) ** 2 + (gy + .5 - sy) ** 2) / (2 * sig * sig)) * b
        col = np.array([1, .78 + .2 * k, .60 + .42 * k], F)
        img[ya:yb, xa:xb] += g[..., None].astype(F) * col
    return img.astype(F)


def scene(W, H, moon_at=(1.20, .42), moon_size=.66, planet=(1.38, 2.36, 1.66), stars=1.0,
          roll=0.0, dim=1.0):
    """Full picture in linear light. Positions are in image heights."""
    img = sky(W, H, stars)
    img = mars(img, *planet)
    if moon_size:
        side = int(round(moon_size * H * 1.25)) // 2 * 2
        col, a = moon(side, roll=roll)
        x0 = int(moon_at[0] * H - side / 2)
        y0 = int(moon_at[1] * H - side / 2)
        ys, xs = slice(max(y0, 0), min(y0 + side, H)), slice(max(x0, 0), min(x0 + side, W))
        sy, sx = slice(ys.start - y0, ys.stop - y0), slice(xs.start - x0, xs.stop - x0)
        img[ys, xs] = img[ys, xs] * (1 - a[sy, sx, None]) + col[sy, sx]
    return img * dim
