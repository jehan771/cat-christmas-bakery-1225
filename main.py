#!/usr/bin/env python3
"""A cat secretly running a Christmas bakery.

Pure Python 3.13 stdlib. Deterministic software rasterizer:
pixel buffer + span fills, ellipses, polygons, thick lines,
alpha blending, and a hand-rolled PNG encoder (zlib + struct).
Writes one 1024x1024 PNG to /output/entry.png
(falls back to ./output/entry.png when /output is not writable).
"""
import math
import os
import struct
import zlib

W = H = 1024
buf = bytearray(W * H * 3)

# ---------- palette ----------
INK      = (62, 34, 22)      # warm dark outline
WALL_T   = (92, 52, 38)
WALL_B   = (140, 86, 54)
FLOOR_T  = (96, 58, 36)
FLOOR_B  = (66, 38, 24)
CREAM    = (250, 238, 214)
PAPER    = (243, 224, 188)
WOOD     = (122, 74, 42)
WOOD_D   = (88, 50, 28)
WOOD_L   = (160, 104, 60)
CAT      = (238, 142, 52)    # orange tabby
CAT_L    = (252, 186, 104)
CAT_D    = (198, 102, 34)
CAT_BELLY= (253, 226, 188)
PINK     = (244, 150, 150)
RED      = (178, 38, 42)
RED_L    = (214, 74, 70)
RED_D    = (128, 26, 32)
GREEN    = (38, 96, 58)
GREEN_L  = (66, 140, 84)
GREEN_D  = (24, 66, 40)
GOLD     = (250, 196, 84)
GOLD_L   = (255, 226, 150)
NIGHT    = (26, 44, 86)
NIGHT_L  = (52, 82, 138)
SNOW     = (238, 246, 255)
BREAD    = (216, 154, 82)
BREAD_D  = (172, 108, 50)
BREAD_L  = (240, 196, 128)
CHOCO    = (96, 54, 34)
GINGER   = (166, 96, 48)
GINGER_D = (126, 68, 32)
WHITE    = (255, 252, 246)
GREY     = (148, 146, 152)
GREY_D   = (104, 102, 110)
OVEN     = (74, 52, 48)
OVEN_D   = (46, 32, 30)
FIRE     = (255, 150, 44)
FIRE_L   = (255, 214, 110)

# ---------- raster core ----------
def _span(y, x1, x2, col, a=255):
    if y < 0 or y >= H:
        return
    x1 = max(0, int(x1)); x2 = min(W - 1, int(x2))
    if x2 < x1:
        return
    i = (y * W + x1) * 3
    n = x2 - x1 + 1
    if a >= 255:
        buf[i:i + n * 3] = bytes(col) * n
    else:
        r, g, b = col
        ia = 255 - a
        for k in range(i, i + n * 3, 3):
            buf[k]     = (r * a + buf[k] * ia) // 255
            buf[k + 1] = (g * a + buf[k + 1] * ia) // 255
            buf[k + 2] = (b * a + buf[k + 2] * ia) // 255

def rect(x, y, w, h, col, a=255):
    for yy in range(int(y), int(y + h)):
        _span(yy, x, x + w - 1, col, a)

def vgrad(x, y, w, h, top, bot):
    for i in range(int(h)):
        t = i / max(1, h - 1)
        col = tuple(int(top[c] + (bot[c] - top[c]) * t) for c in range(3))
        _span(int(y) + i, x, x + w - 1, col)

def ellipse(cx, cy, rx, ry, col, a=255):
    rx = max(0.6, rx); ry = max(0.6, ry)
    y0 = int(math.floor(cy - ry)); y1 = int(math.ceil(cy + ry))
    for yy in range(y0, y1 + 1):
        t = (yy - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _span(yy, cx - dx, cx + dx, col, a)

def circle(cx, cy, r, col, a=255):
    ellipse(cx, cy, r, r, col, a)

def polygon(pts, col, a=255):
    ys = [p[1] for p in pts]
    y0 = int(math.floor(min(ys))); y1 = int(math.ceil(max(ys)))
    n = len(pts)
    for yy in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, y1e = pts[i]; x2, y2e = pts[(i + 1) % n]
            if (y1e <= yy < y2e) or (y2e <= yy < y1e):
                xs.append(x1 + (yy - y1e) * (x2 - x1) / (y2e - y1e))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(yy, xs[i], xs[i + 1], col, a)

def line(x1, y1, x2, y2, wdt, col, a=255):
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(dist / max(1.0, wdt * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, wdt / 2, col, a)

def curve(pts, wdt, col, a=255):
    """Quadratic bezier through 3 points, or polyline for more."""
    if len(pts) == 3:
        (x0, y0), (x1, y1), (x2, y2) = pts
        prev = None
        for i in range(61):
            t = i / 60
            x = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * x1 + t * t * x2
            y = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * y1 + t * t * y2
            if prev:
                line(prev[0], prev[1], x, y, wdt, col, a)
            prev = (x, y)
    else:
        for i in range(len(pts) - 1):
            line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], wdt, col, a)

def outline_ellipse(cx, cy, rx, ry, wdt, col, a=255):
    steps = max(24, int((rx + ry) * 1.6))
    for i in range(steps + 1):
        t = 2 * math.pi * i / steps
        circle(cx + rx * math.cos(t), cy + ry * math.sin(t), wdt / 2, col, a)

def rrect(x, y, w, h, r, col, a=255):
    rect(x + r, y, w - 2 * r, h, col, a)
    rect(x, y + r, w, h - 2 * r, col, a)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, col, a)

def rrect_outline(x, y, w, h, r, wdt, col, a=255):
    line(x + r, y, x + w - r, y, wdt, col, a)
    line(x + r, y + h, x + w - r, y + h, wdt, col, a)
    line(x, y + r, x, y + h - r, wdt, col, a)
    line(x + w, y + r, x + w, y + h - r, wdt, col, a)
    for cx, cy, a0 in ((x + r, y + r, 180), (x + w - r, y + r, 270),
                       (x + w - r, y + h - r, 0), (x + r, y + h - r, 90)):
        for i in range(17):
            t = math.radians(a0 + 90 * i / 16)
            circle(cx + r * math.cos(t), cy + r * math.sin(t), wdt / 2, col, a)

def glow(cx, cy, r, col, peak=90):
    for i in range(6, 0, -1):
        ellipse(cx, cy, r * i / 6, r * i / 6, col, int(peak * (7 - i) / 18))

# ---------- tiny 5x7 bitmap font (small lettering only) ----------
FONT = {
    'A': ["01110","10001","10001","11111","10001","10001","10001"],
    'C': ["01110","10001","10000","10000","10000","10001","01110"],
    'D': ["11100","10010","10001","10001","10001","10010","11100"],
    'E': ["11111","10000","10000","11110","10000","10000","11111"],
    'H': ["10001","10001","10001","11111","10001","10001","10001"],
    'L': ["10000","10000","10000","10000","10000","10000","11111"],
    'M': ["10001","11011","10101","10101","10001","10001","10001"],
    'N': ["10001","11001","10101","10011","10001","10001","10001"],
    'O': ["01110","10001","10001","10001","10001","10001","01110"],
    'P': ["11110","10001","10001","11110","10000","10000","10000"],
    'R': ["11110","10001","10001","11110","10100","10010","10001"],
    'S': ["01111","10000","10000","01110","00001","00001","11110"],
    'U': ["10001","10001","10001","10001","10001","10001","01110"],
    ' ': ["00000"] * 7,
    '!': ["00100","00100","00100","00100","00100","00000","00100"],
}

def text(s, cx, y, scale, col):
    tw = len(s) * 6 * scale - scale
    x = cx - tw / 2
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[' '])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == '1':
                    rect(x + gx * scale, y + gy * scale, scale, scale, col)
        x += 6 * scale
    return tw

# ---------- PNG encoder ----------
def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += buf[y * stride:(y + 1) * stride]
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)

# ---------- little props ----------
def loaf(cx, cy, w, col=BREAD):
    ellipse(cx, cy, w / 2 + 4, w * 0.30 + 4, INK)
    ellipse(cx, cy, w / 2, w * 0.30, col)
    ellipse(cx - w * 0.12, cy - w * 0.10, w * 0.30, w * 0.15, BREAD_L, 160)
    for dx in (-0.22, 0.0, 0.22):
        line(cx + dx * w - 7, cy - w * 0.16, cx + dx * w + 7, cy - w * 0.02, 5, BREAD_D)

def jar(cx, base, w, h, fill):
    rrect(cx - w / 2 - 3, base - h - 3, w + 6, h + 6, 12, INK)
    rrect(cx - w / 2, base - h, w, h, 10, fill)
    ellipse(cx - w * 0.18, base - h * 0.62, w * 0.16, h * 0.30, WHITE, 70)
    rrect(cx - w / 2 - 4, base - h - 16, w + 8, 18, 7, RED)
    rrect_outline(cx - w / 2 - 4, base - h - 16, w + 8, 18, 7, 4, INK)

def gingerbread_man(cx, cy, s):
    line(cx - 14 * s, cy + 6 * s, cx + 14 * s, cy + 6 * s, 11 * s, GINGER)   # arms
    line(cx, cy + 16 * s, cx - 11 * s, cy + 34 * s, 11 * s, GINGER)          # legs
    line(cx, cy + 16 * s, cx + 11 * s, cy + 34 * s, 11 * s, GINGER)
    rrect(cx - 11 * s, cy - 4 * s, 22 * s, 26 * s, 9 * s, GINGER)            # body
    circle(cx, cy - 16 * s, 13 * s, GINGER)                                  # head
    circle(cx - 5 * s, cy - 19 * s, 2.2 * s, WHITE)
    circle(cx + 5 * s, cy - 19 * s, 2.2 * s, WHITE)
    for dy in (4, 12, 20):
        circle(cx, cy + dy * s, 2.4 * s, RED_L)

def mince_pie(cx, cy, r):
    ellipse(cx, cy, r + 3, r * 0.72 + 3, INK)
    ellipse(cx, cy, r, r * 0.72, BREAD)
    ellipse(cx, cy - r * 0.12, r * 0.68, r * 0.42, CHOCO)
    line(cx - r * 0.55, cy - r * 0.30, cx + r * 0.55, cy + r * 0.05, 5, BREAD_L)
    line(cx - r * 0.55, cy + r * 0.05, cx + r * 0.55, cy - r * 0.30, 5, BREAD_L)
    circle(cx, cy - r * 0.14, 4, RED_L)

def croissant(cx, cy, s):
    # crescent: fat middle, tapered tips curling down-forward
    segs = ((-44, 13, 10), (-30, 2, 17), (-13, -5, 22), (5, -6, 23),
            (22, -2, 19), (36, 6, 14), (46, 16, 9))
    for dx, dy, r in segs:
        circle(cx + dx * s, cy + dy * s, (r + 3) * s, INK)
    for dx, dy, r in segs:
        circle(cx + dx * s, cy + dy * s, r * s, BREAD)
        ellipse(cx + dx * s - 4 * s, cy + dy * s - 7 * s,
                r * 0.45 * s, r * 0.26 * s, BREAD_L, 150)
    for dx, dy in ((-21, -2), (-4, -6), (14, -4), (29, 2)):
        line(cx + dx * s, cy + (dy - 13) * s, cx + (dx + 5) * s,
             cy + (dy + 13) * s, 4.5 * s, BREAD_D)

def holly(cx, cy, s=1.0):
    ellipse(cx - 13 * s, cy, 15 * s, 7 * s, GREEN)
    ellipse(cx + 13 * s, cy, 15 * s, 7 * s, GREEN_L)
    ellipse(cx, cy - 10 * s, 7 * s, 14 * s, GREEN)
    for dx, dy in ((-5, 4), (5, 4), (0, 10)):
        circle(cx + dx * s, cy + dy * s, 6 * s, RED)
        circle(cx + dx * s - 2 * s, cy + dy * s - 2 * s, 2 * s, WHITE, 200)

def star(cx, cy, r, col=GOLD_L, a=220):
    polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
             (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
             (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
             (cx - r * 0.28, cy - r * 0.28)], col, a)

def paw_print(cx, cy, s, col, a):
    ellipse(cx, cy, 11 * s, 9 * s, col, a)
    for dx, dy in ((-13, -8), (-4.5, -13), (4.5, -13), (13, -8)):
        ellipse(cx + dx * s, cy + dy * s, 4.6 * s, 6 * s, col, a)

# ---------- scene ----------
def draw():
    # wall + floor
    vgrad(0, 0, W, 806, WALL_T, WALL_B)
    vgrad(0, 806, W, H - 806, FLOOR_T, FLOOR_B)
    for i in range(9):  # wall planks, faint
        rect(60 + i * 118, 0, 3, 806, INK, 36)
    rect(0, 800, W, 8, WOOD_D)
    for yy in (852, 902, 956):
        rect(0, yy, W, 4, INK, 70)
    for xx in (120, 340, 560, 780, 950):
        line(xx, 808, xx - 60, 1024, 4, INK, 55)
    glow(512, 440, 470, GOLD, 52)          # warm room light
    ellipse(512, 980, 380, 46, RED_D)      # rug
    outline_ellipse(512, 980, 348, 38, 6, GOLD, 150)
    outline_ellipse(512, 980, 300, 30, 4, CREAM, 110)

    # ----- window with snowy night (left) -----
    rrect(52, 72, 272, 312, 30, WOOD_D)
    rrect_outline(52, 72, 272, 312, 30, 6, INK)
    rrect(70, 90, 236, 276, 22, NIGHT)
    ellipse(148, 152, 68, 48, NIGHT_L, 120)
    for sx, sy in ((105,130),(150,105),(205,140),(120,205),(275,120),
                   (95,265),(255,215),(170,175),(290,300),(110,320)):
        star(sx, sy, 6, SNOW, 200)
    circle(248, 158, 34, SNOW)             # moon
    circle(232, 148, 30, NIGHT)
    polygon([(70,366),(70,322),(140,296),(215,330),(306,308),(306,366)], SNOW)
    polygon([(70,366),(70,344),(160,322),(245,348),(306,336),(306,366)], (205,224,248))
    for sx, sy in ((100,180),(180,240),(265,265),(135,285),(225,110),(85,240)):
        circle(sx, sy, 4, SNOW, 220)
    rect(182, 90, 12, 276, WOOD_D)         # muntins
    rect(70, 222, 236, 12, WOOD_D)
    rrect(40, 378, 296, 24, 10, WOOD_L)    # sill
    rrect_outline(40, 378, 296, 24, 10, 5, INK)
    ellipse(110, 380, 62, 13, SNOW)
    ellipse(268, 382, 52, 11, SNOW)
    # CLOSED sign hanging in the window (but someone is baking...)
    line(150, 234, 132, 272, 4, INK); line(226, 234, 244, 272, 4, INK)
    rrect(118, 270, 140, 50, 8, PAPER)
    rrect_outline(118, 270, 140, 50, 8, 5, INK)
    text("CLOSED", 188, 284, 3, RED_D)

    # ----- wreath (top, between hat and clock) -----
    for i in range(26):
        t = 2 * math.pi * i / 26
        circle(712 + 46 * math.cos(t), 152 + 46 * math.sin(t), 21,
               GREEN if i % 2 else GREEN_D)
    for i in range(13):
        t = 2 * math.pi * i / 13 + 0.2
        circle(712 + 46 * math.cos(t), 152 + 46 * math.sin(t), 6, RED_L)
        circle(712 + 46 * math.cos(t) - 2, 152 + 46 * math.sin(t) - 2, 2, WHITE, 200)
    polygon([(712,206),(682,190),(686,222)], RED)   # bow
    polygon([(712,206),(742,190),(738,222)], RED)
    circle(712, 206, 9, RED_D)

    # ----- clock: midnight -----
    circle(884, 164, 64, WOOD_D); outline_ellipse(884, 164, 64, 64, 6, INK)
    circle(884, 164, 52, CREAM)
    for i in range(12):
        t = 2 * math.pi * i / 12
        circle(884 + 43 * math.cos(t), 164 + 43 * math.sin(t), 3.5, INK)
    line(884, 164, 884, 122, 7, INK)       # both hands up = 12:00
    line(884, 164, 896, 128, 5, RED)
    circle(884, 164, 6, RED_D)
    star(884, 96, 11)

    # ----- shelf of bread & jars (left) -----
    rect(34, 540, 168, 16, WOOD); rect(34, 540, 168, 6, WOOD_L)
    rrect_outline(34, 540, 168, 16, 6, 4, INK)
    line(58, 556, 58, 588, 9, WOOD_D); line(178, 556, 178, 588, 9, WOOD_D)
    loaf(112, 512, 112)
    holly(186, 524, 0.8)

    # ----- oven (right, glowing) -----
    glow(868, 600, 205, FIRE, 78)
    rect(930, 356, 38, 104, OVEN_D); rrect_outline(930, 356, 38, 104, 8, 5, INK)
    ellipse(949, 356, 24, 9, GREY_D)
    curve([(949, 344), (934, 318), (952, 296)], 8, WHITE, 110)  # chimney smoke
    rrect(752, 448, 232, 332, 26, (96, 66, 58))
    rrect_outline(752, 448, 232, 332, 26, 6, INK)
    ellipse(868, 458, 104, 19, OVEN_D)
    ellipse(868, 454, 92, 14, (120, 88, 76))
    for kx in (806, 868, 930):
        circle(kx, 492, 13, GOLD); circle(kx - 4, 488, 4, GOLD_L)
        outline_ellipse(kx, 492, 13, 13, 4, INK)
    rrect(792, 518, 154, 206, 66, OVEN_D)          # arched door, fire visible
    rrect(806, 532, 126, 178, 56, (110, 38, 16))
    def flame(cx, base, h, w, col):
        polygon([(cx - w, base), (cx - w * 0.72, base - h * 0.42),
                 (cx - w * 0.28, base - h * 0.72), (cx, base - h),
                 (cx + w * 0.34, base - h * 0.68), (cx + w * 0.74, base - h * 0.40),
                 (cx + w, base)], col)
    flame(838, 706, 118, 30, (232, 84, 28))
    flame(902, 706, 132, 32, (232, 84, 28))
    flame(870, 708, 152, 38, FIRE)
    flame(848, 706, 88, 20, FIRE_L)
    flame(894, 706, 96, 21, FIRE_L)
    flame(870, 708, 104, 24, (255, 226, 140))
    flame(870, 708, 58, 13, (255, 248, 214))
    line(820, 704, 918, 690, 16, CHOCO)            # logs in front of flames
    line(826, 688, 912, 706, 14, GINGER_D)
    circle(824, 702, 9, BREAD_L); circle(914, 692, 9, BREAD_L)
    rrect_outline(792, 518, 154, 206, 66, 7, GOLD)
    line(816, 510, 922, 510, 10, GREY_D)           # handle
    # oven mitt hanging on the side
    ellipse(764, 586, 23, 35, RED); ellipse(745, 608, 14, 19, RED)
    ellipse(764, 586, 23, 35, RED_L, 60)
    rect(746, 544, 36, 14, CREAM)

    # ================= THE CAT =================
    # tail curling round the left, tip holding a candy cane
    curve([(404, 684), (212, 664), (198, 468)], 58, INK)
    curve([(404, 684), (212, 664), (198, 468)], 46, CAT)
    for tx, ty in ((262, 646), (228, 592), (210, 532), (202, 486)):
        line(tx - 18, ty + 10, tx + 20, ty - 12, 15, CAT_D)
    ellipse(200, 458, 23, 29, CAT_L)
    line(186, 446, 214, 434, 12, CAT_D)
    curve([(200, 452), (198, 386), (238, 380)], 18, INK)       # candy cane
    curve([(200, 452), (198, 386), (238, 380)], 13, WHITE)
    for cy_ in (434, 410):
        line(191, cy_, 208, cy_ - 9, 9, RED)
    line(218, 373, 233, 390, 9, RED)

    # body + apron
    ellipse(512, 648, 160, 176, INK)
    ellipse(512, 648, 152, 168, CAT)
    ellipse(512, 700, 104, 108, CAT_BELLY)
    polygon([(424,636),(600,636),(642,800),(382,800)], RED)   # apron skirt
    polygon([(424,636),(512,636),(512,800),(382,800)], RED_L, 70)
    line(424, 636, 382, 800, 6, INK); line(600, 636, 642, 800, 6, INK)
    rrect(446, 528, 132, 122, 26, RED)                          # bib
    rrect_outline(446, 528, 132, 122, 26, 6, INK)
    line(462, 532, 428, 470, 11, RED_D)                         # straps
    line(562, 532, 596, 470, 11, RED_D)
    paw_print(512, 592, 1.7, GOLD_L, 255)
    rrect(472, 700, 80, 58, 12, RED_D)                          # pocket
    rrect_outline(472, 700, 80, 58, 12, 5, CREAM)
    line(496, 700, 488, 664, 12, WOOD_L)                        # spoon in pocket
    ellipse(486, 656, 15, 19, GREY)

    # left arm raised with a rolling pin
    line(398, 588, 306, 478, 62, INK)
    line(398, 588, 306, 478, 50, CAT)
    line(214, 532, 368, 398, 46, INK)                           # rolling pin
    line(214, 532, 368, 398, 36, BREAD_L)
    line(196, 548, 222, 524, 18, WOOD_D)
    line(360, 406, 388, 382, 18, WOOD_D)
    circle(300, 470, 36, INK); circle(300, 470, 31, CAT)
    for dx, dy in ((-13, -6), (0, -13), (13, -6)):
        ellipse(300 + dx, 470 + dy, 7, 9, PINK)
    ellipse(300, 484, 13, 10, PINK)

    # right arm holding a tray of gingerbread men toward the oven
    line(626, 592, 724, 566, 62, INK)
    line(626, 592, 724, 566, 50, CAT)
    ellipse(806, 550, 112, 27, INK)
    ellipse(806, 546, 108, 25, GREY_D)
    ellipse(806, 542, 96, 20, GREY)
    for gx in (748, 806, 862):
        gingerbread_man(gx, 500, 1.05)
    for sx in (762, 820):                                       # steam curls
        curve([(sx, 452), (sx - 14, 426), (sx + 3, 402)], 5, WHITE, 120)
    circle(722, 572, 34, INK); circle(722, 572, 29, CAT)
    for dx, dy in ((-12, -8), (2, -14), (14, -6)):
        ellipse(722 + dx, 572 + dy, 7, 9, PINK)

    # ears
    polygon([(372,330),(344,176),(492,252)], INK)   # ears poke out past the hat
    polygon([(652,330),(680,176),(532,252)], INK)
    polygon([(384,318),(362,198),(484,258)], CAT)
    polygon([(640,318),(662,198),(540,258)], CAT)
    polygon([(396,292),(384,224),(448,262)], PINK)
    polygon([(628,292),(640,224),(576,262)], PINK)

    # head
    ellipse(512, 372, 166, 146, INK)
    ellipse(512, 372, 158, 138, CAT)
    ellipse(420, 428, 62, 52, CAT_L, 130)
    ellipse(604, 428, 62, 52, CAT_L, 130)
    for dx in (-42, 0, 42):                                     # forehead stripes
        line(512 + dx, 252, 512 + dx * 1.15, 292, 13, CAT_D)
    for sgn in (-1, 1):                                         # cheek stripes
        line(512 + sgn * 128, 392, 512 + sgn * 152, 384, 10, CAT_D)
        line(512 + sgn * 124, 428, 512 + sgn * 148, 432, 10, CAT_D)
    ellipse(512, 436, 84, 58, CAT_BELLY)                        # muzzle
    ellipse(404, 452, 30, 18, PINK, 110)                        # blush
    ellipse(620, 452, 30, 18, PINK, 110)
    # wide caught-in-the-act eyes, staring at the viewer
    for ex in (450, 574):
        ellipse(ex, 364, 38, 46, INK)
        ellipse(ex, 364, 34, 42, WHITE)
        circle(ex, 370, 19, (40, 26, 18))
        circle(ex - 7, 360, 7, WHITE)
        circle(ex + 8, 380, 3.5, WHITE)
    curve([(408, 306), (450, 288), (492, 304)], 10, CAT_D)      # raised brows
    curve([(532, 304), (574, 288), (616, 306)], 10, CAT_D)
    polygon([(496,408),(528,408),(512,428)], PINK)             # nose
    ellipse(512, 452, 14, 18, INK)                              # "o" mouth
    ellipse(512, 460, 9, 8, (214, 96, 110))
    polygon([(502,438),(510,438),(506,450)], WHITE)             # tiny fang
    for sgn in (-1, 1):                                         # whiskers
        for dy, tilt in ((-8, -14), (6, 2), (20, 18)):
            line(512 + sgn * 58, 428 + dy, 512 + sgn * 168, 428 + dy + tilt,
                 4, WHITE, 210)
    for fx, fy in ((452, 470), (580, 486), (512, 300)):         # flour dust
        circle(fx, fy, 9, WHITE, 120)

    # chef hat
    for hx, hy, hr in ((440,214,60),(584,214,60),(476,164,54),(548,164,54),(512,196,74)):
        circle(hx, hy, hr + 7, INK)
    for hx, hy, hr in ((440,214,60),(584,214,60),(476,164,54),(548,164,54),(512,196,74)):
        circle(hx, hy, hr, WHITE)
    ellipse(512, 246, 104, 34, (214, 220, 232), 130)            # hat shading
    ellipse(468, 168, 40, 26, WHITE, 160)
    rrect(406, 232, 212, 56, 18, WHITE)
    rrect_outline(406, 232, 212, 56, 18, 6, INK)
    rect(422, 262, 180, 5, (205, 212, 226))
    holly(596, 252, 1.0)

    # ================= counter =================
    ellipse(512, 986, 430, 30, INK, 90)                         # ground shadow
    # stool + feet peeking under the counter (the secret!)
    line(452, 884, 428, 968, 16, WOOD_D)
    line(572, 884, 596, 968, 16, WOOD_D)
    line(436, 938, 588, 938, 13, WOOD)
    line(472, 884, 472, 924, 40, INK); line(472, 884, 472, 924, 32, CAT)
    line(552, 884, 552, 924, 40, INK); line(552, 884, 552, 924, 32, CAT)
    ellipse(472, 930, 42, 21, INK); ellipse(472, 928, 38, 18, CAT)
    ellipse(552, 930, 42, 21, INK); ellipse(552, 928, 38, 18, CAT)
    for fx in (448, 472, 496, 528, 552, 576):                    # toe beans
        ellipse(fx, 922, 7, 6, PINK)
    ellipse(472, 938, 15, 8, PINK)
    ellipse(552, 938, 15, 8, PINK)
    rect(128, 884, 26, 84, WOOD_D); rect(870, 884, 26, 84, WOOD_D)  # counter legs

    rrect(104, 748, 816, 142, 14, WOOD)                         # front panel
    rrect_outline(104, 748, 816, 142, 14, 6, INK)
    for i in range(6):
        rect(150 + i * 132, 762, 4, 114, WOOD_D, 120)
    # glass display with pies (left)
    rrect(136, 776, 402, 92, 12, (70, 42, 30))
    for px in (196, 282, 368, 454):
        mince_pie(px, 812, 34)
        mince_pie(px + 18, 850, 30)
    rrect(136, 776, 402, 92, 12, (255, 226, 170), 46)
    line(180, 860, 300, 784, 16, WHITE, 60)
    rrect_outline(136, 776, 402, 92, 12, 6, GOLD)
    # little sign on the counter front
    rrect(622, 778, 262, 78, 10, PAPER)
    rrect_outline(622, 778, 262, 78, 10, 6, INK)
    text("NO HUMANS", 753, 792, 4, RED_D)
    paw_print(753, 842, 0.85, RED_D, 255)
    # counter top slab
    rrect(82, 716, 860, 40, 14, WOOD_L)
    rrect_outline(82, 716, 860, 40, 14, 6, INK)
    rect(100, 724, 824, 6, (196, 140, 88))
    paw_print(300, 738, 0.8, WHITE, 170)                        # floury paw prints
    paw_print(612, 740, 0.8, WHITE, 150)
    paw_print(700, 734, 0.65, WHITE, 130)
    # pine garland swagged along the counter front
    for gx in (112, 312, 512, 712):
        curve([(gx, 754), (gx + 100, 788), (gx + 200, 754)], 13, GREEN_D)
        curve([(gx, 752), (gx + 100, 784), (gx + 200, 752)], 8, GREEN)
        for i in range(1, 6):
            t = i / 6
            bx = gx + 200 * t
            by = (1 - t) ** 2 * 752 + 2 * (1 - t) * t * 784 + t * t * 752
            circle(bx, by + 5, 5.5, RED_L if i % 2 else GOLD)
    holly(512, 762, 0.9)

    # ----- bakes on the counter -----
    # gingerbread house (left)
    ellipse(208, 722, 104, 16, INK, 80)
    rrect(132, 614, 152, 106, 8, GINGER)
    rrect_outline(132, 614, 152, 106, 8, 6, GINGER_D)
    polygon([(116,622),(208,540),(300,622)], CHOCO)
    line(120, 618, 208, 542, 15, SNOW)                          # snow on the slopes
    line(208, 542, 296, 618, 15, SNOW)
    for i in range(5):
        t = i / 4
        circle(140 + 58 * t, 600 - 48 * t, 7, (RED_L, GOLD, GREEN_L, CREAM)[i % 4])
        circle(276 - 58 * t, 600 - 48 * t, 7, (GOLD, GREEN_L, CREAM, RED_L)[i % 4])
    rrect(188, 656, 42, 64, 18, CHOCO)                          # door
    circle(220, 690, 4, GOLD)
    for wx in (152, 244):
        rrect(wx, 640, 30, 34, 6, GOLD_L)
        rrect_outline(wx, 640, 30, 34, 6, 4, GINGER_D)
        line(wx + 15, 640, wx + 15, 674, 4, GINGER_D)
    rect(248, 552, 24, 40, GINGER_D)                            # chimney
    ellipse(260, 548, 20, 9, SNOW)
    curve([(262, 536), (248, 514), (262, 494)], 5, WHITE, 105)
    holly(208, 636, 0.8)

    # tiered cake (centre-left)
    ellipse(372, 720, 78, 14, INK, 80)
    rect(364, 688, 16, 30, GREY_D)
    ellipse(372, 690, 72, 15, GREY); outline_ellipse(372, 690, 72, 15, 4, INK)
    rrect(312, 632, 120, 56, 12, CREAM); rrect_outline(312, 632, 120, 56, 12, 5, INK)
    for i in range(6):
        circle(330 + i * 17, 640, 9, CREAM)
    rrect(330, 584, 84, 50, 12, (250, 214, 220)); rrect_outline(330, 584, 84, 50, 12, 5, INK)
    for i in range(5):
        circle(344 + i * 15, 592, 8, (250, 214, 220))
        circle(344 + i * 15, 580, 7, RED)
        circle(342 + i * 15, 577, 2.5, WHITE, 220)
    holly(372, 560, 0.9)

    # mince pies + croissants (centre / right)
    ellipse(520, 722, 96, 16, GREY_D); ellipse(520, 718, 90, 14, GREY)
    mince_pie(478, 700, 36); mince_pie(540, 696, 38); mince_pie(512, 716, 34)
    ellipse(672, 722, 92, 16, GREY_D); ellipse(672, 718, 86, 14, GREY)
    croissant(640, 698, 1.0); croissant(706, 702, 0.9)

    # low candy bowl (right) so the oven fire stays visible behind it
    ellipse(866, 722, 56, 12, INK, 80)
    for i, (dx, dy) in enumerate(((-32,-28),(-11,-34),(12,-34),(32,-28),
                                  (-20,-46),(2,-50),(23,-45))):
        circle(866 + dx, 722 + dy, 13.5, (RED_L, GOLD, GREEN_L, PINK, CREAM)[i % 5])
        circle(866 + dx - 4, 718 + dy, 4, WHITE, 210)
    polygon([(812,696),(920,696),(900,722),(832,722)], RED)
    polygon([(812,696),(866,696),(866,722),(832,722)], RED_L, 80)
    ellipse(866, 696, 54, 11, CREAM)
    outline_ellipse(866, 696, 54, 11, 5, INK)
    holly(866, 710, 0.65)

    # mouse helper on the floor, hauling a sugar cube up to the counter
    curve([(736, 958), (692, 972), (678, 940)], 8, PINK)
    ellipse(772, 946, 44, 34, INK); ellipse(772, 946, 40, 30, GREY)
    ellipse(784, 956, 24, 18, (206, 204, 210))
    circle(814, 922, 27, INK); circle(814, 922, 23, GREY)
    circle(800, 896, 16, GREY_D); circle(800, 896, 10, PINK)
    circle(828, 900, 13, GREY_D); circle(828, 900, 8, PINK)
    polygon([(830,914),(856,928),(828,938)], GREY)              # snout
    circle(854, 927, 5, PINK)
    circle(820, 918, 5, INK); circle(822, 916, 1.8, WHITE)
    line(838, 932, 866, 928, 3, WHITE, 200)
    line(838, 937, 864, 942, 3, WHITE, 200)
    polygon([(728,876),(742,862),(786,862),(772,876)], (226, 234, 246))  # cube top
    polygon([(772,876),(786,862),(786,906),(772,920)], (198, 210, 228))  # cube side
    rrect(728, 876, 44, 44, 6, WHITE)                           # sugar cube front
    rrect_outline(728, 876, 44, 44, 6, 5, GREY_D)
    line(728, 876, 742, 862, 4, GREY_D); line(772, 876, 786, 862, 4, GREY_D)
    line(742, 862, 786, 862, 4, GREY_D); line(786, 862, 786, 906, 4, GREY_D)
    star(722, 856, 9, GOLD_L, 230)
    line(762, 928, 756, 908, 13, GREY_D)                        # arms up to cube
    line(786, 922, 772, 906, 13, GREY_D)
    rrect(788, 938, 46, 15, 7, RED)                             # tiny scarf
    ellipse(756, 976, 20, 9, GREY_D)                            # feet
    ellipse(800, 976, 20, 9, GREY_D)

    # floury paw prints trailing across the floor
    paw_print(238, 946, 1.0, WHITE, 120)
    paw_print(322, 978, 1.0, WHITE, 100)
    paw_print(918, 946, 1.0, WHITE, 110)

    # ----- string lights across the top (foreground) -----
    bulb_cols = (RED_L, GOLD, GREEN_L, (255, 170, 120))
    for (x0, y0, x1, y1, x2, y2) in ((-10, 34, 256, 128, 512, 30),
                                      (512, 30, 768, 128, 1034, 34)):
        curve([(x0, y0), (x1, y1), (x2, y2)], 4, INK)
        for i in range(1, 8):
            t = i / 8
            bx = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * x1 + t * t * x2
            by = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * y1 + t * t * y2
            col = bulb_cols[i % 4]
            glow(bx, by + 22, 34, col, 80)
            line(bx, by, bx, by + 12, 5, INK)
            ellipse(bx, by + 24, 10, 13, col)
            circle(bx - 3, by + 19, 3.5, WHITE, 230)
    star(356, 120, 12); star(668, 300, 10); star(120, 452, 9)

    # soft vignette
    for cx, cy in ((0, 0), (W, 0), (0, H), (W, H)):
        for i in range(4, 0, -1):
            ellipse(cx, cy, 300 * i / 4, 300 * i / 4, INK, 13)

def main():
    draw()
    try:
        os.makedirs("/output", exist_ok=True)
        path = "/output/entry.png"
        size = write_png(path)
    except OSError:
        os.makedirs("output", exist_ok=True)
        path = os.path.join("output", "entry.png")
        size = write_png(path)
    print(f"wrote {path} ({size} bytes, {W}x{H})")

if __name__ == "__main__":
    main()
