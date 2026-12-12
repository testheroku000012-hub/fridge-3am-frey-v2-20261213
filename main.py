#!/usr/bin/env python3
"""One image: the fridge at 3 a.m. -- a pea pool party on a butter slide.

Pure standard library. Draws a 1024x1024 PNG with analytic
anti-aliased shapes (signed-distance coverage) and writes it to
/output/entry.png, falling back to ./output/entry.png locally.
"""
import math
import os
import struct
import zlib

W = H = 1024
px = bytearray(W * H * 3)


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def blend(x, y, color, alpha):
    if alpha <= 0.0 or x < 0 or y < 0 or x >= W or y >= H:
        return
    i = (y * W + x) * 3
    a = clamp(alpha)
    px[i] = int(px[i] * (1 - a) + color[0] * a)
    px[i + 1] = int(px[i + 1] * (1 - a) + color[1] * a)
    px[i + 2] = int(px[i + 2] * (1 - a) + color[2] * a)


def fill_sdf(x0, y0, x1, y1, sdf, color, soft=1.6, max_alpha=1.0):
    for y in range(max(0, int(y0)), min(H, int(y1) + 1)):
        for x in range(max(0, int(x0)), min(W, int(x1) + 1)):
            d = sdf(x + 0.5, y + 0.5)
            if d < soft:
                blend(x, y, color, max_alpha * clamp(0.5 - d / (2 * soft)))


def disc(cx, cy, r, color, soft=1.6):
    fill_sdf(cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2,
             lambda x, y: math.hypot(x - cx, y - cy) - r, color, soft)


def glow(cx, cy, r, color, alpha):
    fill_sdf(cx - r, cy - r, cx + r, cy + r,
             lambda x, y: math.hypot(x - cx, y - cy) - r * 0.55,
             color, soft=r * 0.45, max_alpha=alpha)


def ellipse(cx, cy, rx, ry, color, soft=1.6):
    def sdf(x, y):
        q = math.hypot((x - cx) / rx, (y - cy) / ry)
        return (q - 1.0) * min(rx, ry)
    fill_sdf(cx - rx - 2, cy - ry - 2, cx + rx + 2, cy + ry + 2, sdf, color, soft)


def rrect(cx, cy, hw, hh, rad, color, angle=0.0, soft=1.6):
    ca, sa = math.cos(angle), math.sin(angle)
    ext = math.hypot(hw, hh) + 3

    def sdf(x, y):
        dx, dy = x - cx, y - cy
        lx = dx * ca + dy * sa
        ly = -dx * sa + dy * ca
        qx = abs(lx) - (hw - rad)
        qy = abs(ly) - (hh - rad)
        ax, ay = max(qx, 0.0), max(qy, 0.0)
        return math.hypot(ax, ay) + min(max(qx, qy), 0.0) - rad
    fill_sdf(cx - ext, cy - ext, cx + ext, cy + ext, sdf, color, soft)


def capsule(xa, ya, xb, yb, r, color, soft=1.6):
    vx, vy = xb - xa, yb - ya
    vv = vx * vx + vy * vy or 1.0

    def sdf(x, y):
        t = clamp(((x - xa) * vx + (y - ya) * vy) / vv)
        return math.hypot(x - (xa + t * vx), y - (ya + t * vy)) - r
    fill_sdf(min(xa, xb) - r - 2, min(ya, yb) - r - 2,
             max(xa, xb) + r + 2, max(ya, yb) + r + 2, sdf, color, soft)


def poly(points, color, soft=1.6):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]

    def inside(x, y):
        c = False
        j = len(points) - 1
        for i in range(len(points)):
            xi, yi = points[i]
            xj, yj = points[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                c = not c
            j = i
        return c

    def sdf(x, y):
        best = 1e9
        j = len(points) - 1
        for i in range(len(points)):
            ax, ay = points[j]
            bx, by = points[i]
            vx, vy = bx - ax, by - ay
            vv = vx * vx + vy * vy or 1.0
            t = clamp(((x - ax) * vx + (y - ay) * vy) / vv)
            best = min(best, math.hypot(x - (ax + t * vx), y - (ay + t * vy)))
            j = i
        return -best if inside(x, y) else best
    fill_sdf(min(xs) - 2, min(ys) - 2, max(xs) + 2, max(ys) + 2, sdf, color, soft)


def arc(cx, cy, r, a0, a1, width, color):
    steps = max(8, int(abs(a1 - a0) * r / 4))
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = (cx + r * math.cos(a), cy + r * math.sin(a))
        if prev:
            capsule(prev[0], prev[1], p[0], p[1], width, color)
        prev = p


def ring(cx, cy, r, width, color):
    def sdf(x, y):
        return abs(math.hypot(x - cx, y - cy) - r) - width
    fill_sdf(cx - r - width - 2, cy - r - width - 2,
             cx + r + width + 2, cy + r + width + 2, sdf, color)


def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw.extend(px[y * W * 3:(y + 1) * W * 3])

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


INK = (24, 32, 48)
CREAM = (255, 243, 214)


def pea(cx, cy, r, mood="grin", tilt=0.0):
    # little arms up, body, shine, face
    capsule(cx - r * 0.8, cy + r * 0.1, cx - r * 1.45, cy - r * 0.85, r * 0.16, (46, 140, 62))
    capsule(cx + r * 0.8, cy + r * 0.1, cx + r * 1.45, cy - r * 0.85, r * 0.16, (46, 140, 62))
    disc(cx - r * 1.5, cy - r * 0.92, r * 0.22, (84, 196, 96))
    disc(cx + r * 1.5, cy - r * 0.92, r * 0.22, (84, 196, 96))
    disc(cx, cy, r, (62, 172, 78))
    disc(cx, cy + r * 0.18, r * 0.92, (84, 196, 96))
    ellipse(cx - r * 0.38, cy - r * 0.42, r * 0.30, r * 0.18, (190, 240, 170))
    ex = r * 0.34
    if mood == "wow":
        disc(cx - ex, cy - r * 0.12, r * 0.13, INK)
        disc(cx + ex, cy - r * 0.12, r * 0.13, INK)
        ellipse(cx, cy + r * 0.38, r * 0.20, r * 0.26, (90, 40, 40))
    elif mood == "happy":
        arc(cx - ex, cy - r * 0.02, r * 0.16, math.pi * 1.08, math.pi * 1.92, r * 0.07, INK)
        arc(cx + ex, cy - r * 0.02, r * 0.16, math.pi * 1.08, math.pi * 1.92, r * 0.07, INK)
        arc(cx, cy + r * 0.18, r * 0.34, math.pi * 0.15, math.pi * 0.85, r * 0.08, INK)
    else:
        disc(cx - ex, cy - r * 0.14, r * 0.11, INK)
        disc(cx + ex, cy - r * 0.14, r * 0.11, INK)
        disc(cx - ex + r * 0.04, cy - r * 0.18, r * 0.04, (255, 255, 255))
        disc(cx + ex + r * 0.04, cy - r * 0.18, r * 0.04, (255, 255, 255))
        arc(cx, cy + r * 0.10, r * 0.38, math.pi * 0.12, math.pi * 0.88, r * 0.09, INK)
    disc(cx - r * 0.58, cy + r * 0.28, r * 0.16, (255, 150, 140))
    disc(cx + r * 0.58, cy + r * 0.28, r * 0.16, (255, 150, 140))


def splash(cx, cy, scale, color=(255, 248, 224)):
    for dx, dy, r in [(-70, -18, 17), (-38, -44, 21), (0, -58, 24),
                      (42, -42, 20), (74, -14, 16), (-95, 4, 12), (98, 6, 12)]:
        disc(cx + dx * scale, cy + dy * scale, r * scale, color)
    ellipse(cx, cy, 105 * scale, 26 * scale, color)


def scene():
    # fridge interior: deep blue-teal gradient, warmer near the bulb
    for y in range(H):
        t = y / H
        top = (18, 42, 66)
        bot = (10, 24, 44)
        row = bytes(int(top[i] * (1 - t) + bot[i] * t) for i in range(3))
        px[y * W * 3:(y + 1) * W * 3] = row * W
    # side walls + back panel
    poly([(0, 0), (96, 70), (96, 954), (0, 1024)], (26, 58, 86))
    poly([(1024, 0), (928, 70), (928, 954), (1024, 1024)], (22, 50, 76))
    rrect(512, 512, 416, 442, 26, (30, 68, 98))
    # bulb glow
    for r, a in [(360, 0.16), (260, 0.18), (175, 0.20), (105, 0.22)]:
        glow(512, 130, r, (255, 214, 130), a)
    capsule(512, 44, 512, 84, 7, (200, 210, 220))
    disc(512, 116, 34, (255, 226, 150))
    disc(512, 116, 22, (255, 246, 205))
    # wall clock, hands at 3:00
    disc(668, 176, 52, (240, 244, 248))
    ring(668, 176, 52, 7, (90, 120, 150))
    capsule(668, 176, 668, 140, 6, INK)
    capsule(668, 176, 702, 176, 6, INK)
    disc(668, 176, 8, (230, 90, 80))
    # shelves
    for sy in (352, 958):
        rrect(512, sy, 416, 13, 8, (140, 180, 205))
        rrect(512, sy - 8, 416, 6, 5, (205, 230, 245))
    # background cast, dimmer: milk carton right, egg carton left
    rrect(826, 262, 58, 82, 10, (226, 236, 244))
    poly([(768, 196), (826, 150), (884, 196)], (190, 212, 230))
    rrect(826, 288, 58, 34, 8, (96, 156, 214))
    arc(800, 238, 13, math.pi * 0.1, math.pi * 0.9, 4, INK)
    arc(852, 238, 13, math.pi * 0.1, math.pi * 0.9, 4, INK)
    ellipse(826, 268, 11, 14, (120, 70, 70))
    rrect(196, 316, 104, 34, 12, (196, 168, 138))
    for i, ex in enumerate((128, 196, 264)):
        ellipse(ex, 282, 34, 44, (250, 240, 222))
        disc(ex - 11, 278, 5, INK)
        disc(ex + 11, 278, 5, INK)
        arc(ex, 288, 11, math.pi * 0.15, math.pi * 0.85, 4, INK)
    # strawberry spectator on the top shelf, cheering the queue
    ellipse(472, 292, 40, 52, (232, 64, 84))
    poly([(472, 352), (438, 314), (506, 314)], (232, 64, 84))
    for dx in (-22, 0, 22):
        capsule(472, 248, 472 + dx, 220, 8, (62, 172, 78))
    capsule(436, 292, 404, 262, 9, (200, 48, 70))
    capsule(508, 292, 540, 262, 9, (200, 48, 70))
    for dx, dy in [(-18, 288), (16, 278), (-6, 318), (20, 314)]:
        ellipse(472 + dx, dy, 5, 8, (255, 214, 170))
    disc(459, 286, 6, INK)
    disc(485, 286, 6, INK)
    arc(472, 294, 12, math.pi * 0.15, math.pi * 0.85, 5, INK)
    # THE BUTTER SLIDE: one giant tilted slab, glossy top, melting lip
    ang = math.radians(24)
    rrect(470, 560, 330, 74, 34, (238, 178, 62), angle=ang)
    rrect(462, 540, 330, 66, 32, (255, 214, 96), angle=ang)
    rrect(450, 522, 318, 52, 28, (255, 232, 148), angle=ang)
    # slide rails of melted butter + drips
    capsule(196, 404, 742, 648, 13, (255, 244, 190))
    capsule(232, 500, 778, 744, 13, (255, 226, 140))
    for dx, dy, ln in [(330, 566, 30), (520, 650, 38), (676, 716, 26)]:
        capsule(dx, dy, dx, dy + ln, 11, (255, 226, 140))
        disc(dx, dy + ln + 6, 13, (255, 232, 148))
    # butter pat the peas queue on, top of the slide
    rrect(212, 392, 92, 40, 16, (255, 232, 148), angle=ang)
    rrect(212, 378, 92, 30, 14, (255, 244, 190), angle=ang)
    # motion streaks behind the sliders
    for x, y in [(300, 452), (452, 540), (598, 626)]:
        capsule(x - 74, y - 30, x - 26, y - 10, 7, (170, 220, 240))
        capsule(x - 84, y + 2, x - 34, y + 16, 7, (140, 200, 230))
    # peas on the slide
    pea(318, 452, 52, "grin")
    pea(478, 544, 58, "wow")
    pea(626, 630, 54, "happy")
    # pea queueing at the top, pea already airborne off the end
    pea(196, 318, 44, "grin")
    pea(806, 700, 56, "wow")
    for x, y, r in [(742, 664, 10), (716, 700, 8), (768, 728, 9)]:
        disc(x, y, r, (255, 244, 190))
    # mashed-potato pool bowl
    ellipse(640, 930, 268, 84, (40, 92, 146))
    ellipse(640, 904, 268, 88, (84, 150, 205))
    ellipse(640, 890, 238, 70, (255, 248, 224))
    ellipse(640, 882, 200, 54, CREAM)
    splash(640, 846, 1.15)
    pea(536, 832, 46, "happy")
    pea(748, 840, 42, "grin")
    # carrot lifeguard on the left, rescue ring, whistle
    poly([(132, 958), (224, 958), (194, 688), (162, 688)], (244, 128, 48))
    poly([(146, 900), (212, 900), (204, 844), (154, 844)], (255, 156, 74))
    capsule(158, 806, 196, 806, 6, (214, 104, 36))
    capsule(152, 872, 206, 872, 6, (214, 104, 36))
    for dx in (-34, 0, 34):
        capsule(178, 694, 178 + dx, 612, 13, (62, 172, 78))
        disc(178 + dx, 606, 18, (84, 196, 96))
    disc(163, 748, 8, INK)
    disc(193, 748, 8, INK)
    arc(178, 758, 16, math.pi * 0.15, math.pi * 0.85, 6, INK)
    disc(148, 776, 10, (255, 150, 140))
    disc(208, 776, 10, (255, 150, 140))
    ring(282, 884, 58, 24, (244, 244, 248))
    for a in (0.4, 1.97, 3.54, 5.11):
        disc(282 + 58 * math.cos(a), 884 + 58 * math.sin(a), 25, (230, 80, 72))
    capsule(206, 820, 258, 856, 13, (244, 128, 48))
    # stray peas + butter puddle on the floor
    ellipse(420, 962, 120, 20, (255, 226, 140))
    pea(392, 922, 34, "happy")
    pea(884, 806, 30, "grin")
    # door-frame shadow strips at the very edges
    rrect(14, 512, 16, 512, 4, (8, 20, 38))
    rrect(1010, 512, 16, 512, 4, (8, 20, 38))


def main():
    scene()
    out = "/output/entry.png"
    try:
        size = write_png(out)
    except OSError:
        out = os.path.join("output", "entry.png")
        size = write_png(out)
    print(out, size)


if __name__ == "__main__":
    main()
