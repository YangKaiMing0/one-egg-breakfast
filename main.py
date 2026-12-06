#!/usr/bin/env python3
"""One Egg, One Legendary Breakfast.

Paints a single legendary breakfast made from one egg and plain kitchen
ingredients -- a glossy sunny-side-up egg, golden toast, bacon, roasted
tomato and avocado on a warm wooden table -- as one PNG image.

Standard library only. Deterministic: the same run always writes the same
bytes. Writes /output/entry.png (1024x1024, well under the 1 MiB gate).
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024
OUT = "/output/entry.png"

# ---------------------------------------------------------------- palette
WOOD_TOP = (124.0, 84.0, 50.0)
WOOD_BOT = (88.0, 56.0, 32.0)
PLATE = (248.0, 246.0, 240.0)
PLATE_RIM = (229.0, 225.0, 216.0)
PLATE_WELL = (241.0, 239.0, 233.0)
CRUST = (172.0, 106.0, 42.0)
CRUMB = (238.0, 196.0, 118.0)
CRUMB_DARK = (214.0, 164.0, 88.0)
EGG_WHITE = (252.0, 250.0, 244.0)
EGG_WHITE_SHADE = (232.0, 226.0, 212.0)
YOLK_HOT = (255.0, 182.0, 8.0)
YOLK_EDGE = (230.0, 118.0, 0.0)
BACON = (148.0, 44.0, 28.0)
BACON_FAT = (216.0, 122.0, 82.0)
TOMATO_SKIN = (196.0, 50.0, 30.0)
TOMATO_FLESH = (232.0, 86.0, 48.0)
AVO = (112.0, 162.0, 62.0)
AVO_LIGHT = (172.0, 202.0, 112.0)
HERB = (46.0, 96.0, 38.0)
BUTTER = (255.0, 214.0, 92.0)
CAPTION = (74.0, 48.0, 26.0)


def clamp(v, lo=0.0, hi=255.0):
    return lo if v < lo else hi if v > hi else v


def mix(a, b, t):
    """Blend colour a towards b by t (0..1)."""
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)


def smoothstep(edge0, edge1, x):
    t = (x - edge0) / (edge1 - edge0)
    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
    return t * t * (3.0 - 2.0 * t)


def sd_round_rect(px, py, cx, cy, hw, hh, ang, r):
    """Signed distance to a rotated rounded rectangle."""
    ca = math.cos(ang)
    sa = math.sin(ang)
    dx = px - cx
    dy = py - cy
    lx = dx * ca + dy * sa
    ly = -dx * sa + dy * ca
    qx = abs(lx) - (hw - r)
    qy = abs(ly) - (hh - r)
    ax = qx if qx > 0.0 else 0.0
    ay = qy if qy > 0.0 else 0.0
    return math.hypot(ax, ay) + (qx if qx > qy else qy) - r


def egg_white_radius(theta):
    """Wobbly radius of the fried egg white, so it reads hand-poured."""
    return 168.0 * (1.0 + 0.085 * math.sin(3.0 * theta + 1.3)
                    + 0.05 * math.sin(5.0 * theta + 0.7)
                    + 0.03 * math.sin(8.0 * theta + 2.1))


# Egg centre and yolk centre.
EX, EY = 655.0, 505.0
YX, YY, YR = 660.0, 500.0, 88.0

# Deterministic herb specks: (x, y, rx, ry, angle).
HERBS = [
    (430, 420, 7, 3, 0.4), (520, 380, 6, 3, -0.5), (610, 355, 7, 3, 0.9),
    (760, 620, 6, 3, 0.2), (560, 830, 7, 3, -0.7), (350, 760, 6, 3, 0.5),
    (700, 700, 6, 3, 1.1), (470, 470, 5, 2, -0.3), (830, 560, 6, 3, 0.7),
    (380, 560, 5, 2, 0.1), (640, 830, 6, 3, -0.9), (800, 420, 5, 2, 0.4),
]

# Avocado slices: (cx, cy, rx, ry, angle).
AVOCADO = [
    (735, 745, 62, 26, -0.45), (775, 720, 62, 26, -0.30),
    (815, 700, 62, 26, -0.15), (850, 685, 58, 25, 0.0),
]

# Roasted tomato halves: (cx, cy, r).
TOMATOES = [(375, 770, 72), (520, 800, 60)]


def render():
    buf = bytearray(W * H * 3)
    sin = math.sin
    cos = math.cos
    hypot = math.hypot
    sqrt = math.sqrt

    for y in range(H):
        fy = float(y)
        row = y * W
        # Wood background: vertical gradient + plank seams + vignette.
        tbg = fy / (H - 1)
        bg_r = WOOD_TOP[0] + (WOOD_BOT[0] - WOOD_TOP[0]) * tbg
        bg_g = WOOD_TOP[1] + (WOOD_BOT[1] - WOOD_TOP[1]) * tbg
        bg_b = WOOD_TOP[2] + (WOOD_BOT[2] - WOOD_TOP[2]) * tbg
        seam = 0.88 if (y % 170) < 3 else 1.0
        for x in range(W):
            fx = float(x)
            dx = fx - 512.0
            dy = fy - 512.0
            dist_c = sqrt(dx * dx + dy * dy)
            # Gentle vignette, brighter near the plate.
            vig = 1.0 - 0.16 * smoothstep(430.0, 760.0, dist_c)
            # Warm light from the top left.
            light = 1.0 + 0.10 * smoothstep(700.0, 0.0, dist_c) \
                * (0.5 + 0.5 * cos(math.atan2(dy, dx) - 2.4))
            r = bg_r * seam * vig * light
            g = bg_g * seam * vig * light
            b = bg_b * seam * vig * light

            # ---- plate shadow (soft ellipse under the plate) ----
            sh_dx = (fx - 522.0) / 400.0
            sh_dy = (fy - 585.0) / 360.0
            sh = sh_dx * sh_dx + sh_dy * sh_dy
            if sh < 1.0:
                k = 0.42 * (1.0 - sh) * (1.0 - 0.35 * smoothstep(0.0, 1.0, sh))
                r *= (1.0 - k)
                g *= (1.0 - k)
                b *= (1.0 - k)

            # ---- plate ----
            pdx = fx - 512.0
            pdy = fy - 545.0
            pd = hypot(pdx, pdy)
            if pd < 388.0:
                # Rim shading: light from top-left, shadow at bottom-right.
                ang = math.atan2(pdy, pdx)
                rim_light = 0.5 + 0.5 * cos(ang - 2.35)
                if pd > 302.0:
                    base = mix(PLATE_RIM, PLATE, 0.35 + 0.45 * rim_light)
                else:
                    base = mix(PLATE_WELL, PLATE, 0.55 + 0.35 * rim_light)
                edge = smoothstep(388.0, 384.0, pd)
                r = base[0] * edge + r * (1.0 - edge)
                g = base[1] * edge + g * (1.0 - edge)
                b = base[2] * edge + b * (1.0 - edge)

                # ---- toast slice 1 (left, tilted) ----
                d = sd_round_rect(fx, fy, 330.0, 610.0, 150.0, 108.0, -0.30, 26.0)
                if d < 2.0:
                    if d < -16.0:
                        crumb = mix(CRUMB, CRUMB_DARK,
                                    0.5 + 0.5 * sin(fx * 0.05) * sin(fy * 0.05))
                        col = crumb
                    else:
                        col = CRUST
                    a = smoothstep(2.0, -2.0, d)
                    r = col[0] * a + r * (1.0 - a)
                    g = col[1] * a + g * (1.0 - a)
                    b = col[2] * a + b * (1.0 - a)

                # ---- toast slice 2 (lower left, overlapping) ----
                d = sd_round_rect(fx, fy, 395.0, 715.0, 140.0, 100.0, -0.12, 24.0)
                if d < 2.0:
                    if d < -16.0:
                        crumb = mix(CRUMB, CRUMB_DARK,
                                    0.5 + 0.5 * sin(fx * 0.06 + 2.0)
                                    * sin(fy * 0.06))
                        col = crumb
                    else:
                        col = CRUST
                    a = smoothstep(2.0, -2.0, d)
                    r = col[0] * a + r * (1.0 - a)
                    g = col[1] * a + g * (1.0 - a)
                    b = col[2] * a + b * (1.0 - a)

                # ---- melting butter pat on toast 1 ----
                d = sd_round_rect(fx, fy, 330.0, 585.0, 34.0, 22.0, -0.30, 8.0)
                if d < 2.0:
                    a = smoothstep(2.0, -2.0, d)
                    r = BUTTER[0] * a + r * (1.0 - a)
                    g = BUTTER[1] * a + g * (1.0 - a)
                    b = BUTTER[2] * a + b * (1.0 - a)

                # ---- bacon strip 1 (wavy, across the top) ----
                if 350.0 < fx < 700.0:
                    cy = 335.0 + 16.0 * sin((fx - 350.0) * 0.018)
                    bd = abs(fy - cy)
                    if bd < 26.0:
                        fat = 0.5 + 0.5 * sin((fx - 350.0) * 0.11)
                        col = mix(BACON, BACON_FAT, 0.45 * fat + 0.1)
                        a = smoothstep(26.0, 20.0, bd)
                        r = col[0] * a + r * (1.0 - a)
                        g = col[1] * a + g * (1.0 - a)
                        b = col[2] * a + b * (1.0 - a)

                # ---- bacon strip 2 ----
                if 380.0 < fx < 690.0:
                    cy = 395.0 + 14.0 * sin((fx - 380.0) * 0.02 + 1.0)
                    bd = abs(fy - cy)
                    if bd < 24.0:
                        fat = 0.5 + 0.5 * sin((fx - 380.0) * 0.13 + 0.6)
                        col = mix(BACON, BACON_FAT, 0.45 * fat + 0.1)
                        a = smoothstep(24.0, 18.0, bd)
                        r = col[0] * a + r * (1.0 - a)
                        g = col[1] * a + g * (1.0 - a)
                        b = col[2] * a + b * (1.0 - a)

                # ---- roasted tomato halves ----
                for (tcx, tcy, tr) in TOMATOES:
                    tdx = fx - tcx
                    tdy = fy - tcy
                    td = hypot(tdx, tdy)
                    if td < tr:
                        inner = smoothstep(tr, tr * 0.55, td)
                        col = mix(TOMATO_SKIN, TOMATO_FLESH, inner)
                        # Juicy centre.
                        if td < tr * 0.45:
                            col = mix(col, (246.0, 150.0, 96.0),
                                      0.6 * (1.0 - td / (tr * 0.45)))
                        a = smoothstep(tr, tr - 3.0, td)
                        r = col[0] * a + r * (1.0 - a)
                        g = col[1] * a + g * (1.0 - a)
                        b = col[2] * a + b * (1.0 - a)

                # ---- avocado fan ----
                for (acx, acy, arx, ary, aang) in AVOCADO:
                    ca = cos(aang)
                    sa = sin(aang)
                    lx = (fx - acx) * ca + (fy - acy) * sa
                    ly = -(fx - acx) * sa + (fy - acy) * ca
                    q = (lx / arx) ** 2 + (ly / ary) ** 2
                    if q < 1.0:
                        col = mix(AVO, AVO_LIGHT, 0.5 + 0.5 * (lx / arx))
                        a = smoothstep(1.0, 0.92, q)
                        r = col[0] * a + r * (1.0 - a)
                        g = col[1] * a + g * (1.0 - a)
                        b = col[2] * a + b * (1.0 - a)

                # ---- the egg: white, then yolk ----
                edx = fx - EX
                edy = fy - EY
                ed = hypot(edx, edy)
                if ed < 210.0:
                    theta = math.atan2(edy, edx)
                    wr = egg_white_radius(theta)
                    if ed < wr + 2.0:
                        # White: brighter at the top-left, gently shaded
                        # towards the frilly edge.
                        shade = 0.5 + 0.5 * cos(theta - 2.35)
                        col = mix(EGG_WHITE_SHADE, EGG_WHITE,
                                  0.45 + 0.45 * shade)
                        # Crisped golden edge where the white meets the pan.
                        edge_gold = smoothstep(wr - 26.0, wr - 4.0, ed)
                        col = mix(col, (222.0, 170.0, 92.0), 0.55 * edge_gold)
                        a = smoothstep(wr + 2.0, wr - 2.0, ed)
                        r = col[0] * a + r * (1.0 - a)
                        g = col[1] * a + g * (1.0 - a)
                        b = col[2] * a + b * (1.0 - a)
                # Yolk: domed, glossy, deep orange at the rim.
                ydx = fx - YX
                ydy = fy - YY
                yd = hypot(ydx, ydy)
                if yd < YR + 2.0:
                    t = yd / YR
                    col = mix(YOLK_HOT, YOLK_EDGE, t * t)
                    # Dome highlight, upper left.
                    hx = (fx - (YX - 30.0)) / 46.0
                    hy = (fy - (YY - 32.0)) / 38.0
                    hd = hx * hx + hy * hy
                    if hd < 1.0:
                        col = mix(col, (255.0, 236.0, 160.0),
                                  0.75 * (1.0 - hd))
                    a = smoothstep(YR + 2.0, YR - 2.0, yd)
                    r = col[0] * a + r * (1.0 - a)
                    g = col[1] * a + g * (1.0 - a)
                    b = col[2] * a + b * (1.0 - a)

                # ---- herb specks ----
                for (hx, hy, hrx, hry, hang) in HERBS:
                    ca = cos(hang)
                    sa = sin(hang)
                    lx = (fx - hx) * ca + (fy - hy) * sa
                    ly = -(fx - hx) * sa + (fy - hy) * ca
                    q = (lx / hrx) ** 2 + (ly / hry) ** 2
                    if q < 1.0:
                        a = smoothstep(1.0, 0.7, q)
                        r = HERB[0] * a + r * (1.0 - a)
                        g = HERB[1] * a + g * (1.0 - a)
                        b = HERB[2] * a + b * (1.0 - a)

            # ---- steam rising above the egg ----
            # Strong enough to read against both the white plate and the
            # dark wood above it; it starts at the egg and curls upward.
            if 560.0 < fx < 780.0 and 110.0 < fy < 420.0:
                for (sx, phase, amp) in ((610.0, 0.0, 26.0),
                                         (665.0, 2.1, 32.0),
                                         (720.0, 4.2, 26.0)):
                    sway = amp * sin((420.0 - fy) * 0.016 + phase)
                    gauss = math.exp(-((fx - (sx + sway)) ** 2) / (2.0 * 30.0 ** 2))
                    rise = smoothstep(420.0, 300.0, fy) * smoothstep(110.0, 200.0, fy)
                    a = 0.34 * gauss * rise
                    if a > 0.004:
                        r = 250.0 * a + r * (1.0 - a)
                        g = 246.0 * a + g * (1.0 - a)
                        b = 238.0 * a + b * (1.0 - a)

            i = (row + x) * 3
            buf[i] = int(clamp(r))
            buf[i + 1] = int(clamp(g))
            buf[i + 2] = int(clamp(b))
    return buf


# ------------------------------------------------------------------ caption
GLYPHS = {
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    ",": ("00000", "00000", "00000", "00000", "00110", "00100", "01000"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
}

CAPTION_TEXT = "ONE EGG, ONE LEGEND"


def draw_caption(buf):
    scale = 4
    cw = 6 * scale  # 5 px glyph + 1 px gap
    total = len(CAPTION_TEXT) * cw - scale
    x0 = (W - total) // 2
    y0 = 952
    for ci, ch in enumerate(CAPTION_TEXT):
        glyph = GLYPHS[ch]
        for gy, bits in enumerate(glyph):
            for gx, bit in enumerate(bits):
                if bit != "1":
                    continue
                px0 = x0 + ci * cw + gx * scale
                py0 = y0 + gy * scale
                for dy in range(scale):
                    for dx in range(scale):
                        px = px0 + dx
                        py = py0 + dy
                        if 0 <= px < W and 0 <= py < H:
                            i = (py * W + px) * 3
                            buf[i] = int(CAPTION[0])
                            buf[i + 1] = int(CAPTION[1])
                            buf[i + 2] = int(CAPTION[2])


# --------------------------------------------------------------------- PNG
def png_bytes(buf):
    def chunk(kind, data):
        out = struct.pack(">I", len(data)) + kind + data
        out += struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        return out

    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)  # filter: none
        raw += buf[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    buf = render()
    draw_caption(buf)
    data = png_bytes(buf)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "wb") as f:
        f.write(data)
    print("wrote %s (%d bytes, %dx%d)" % (OUT, len(data), W, H))


if __name__ == "__main__":
    main()
