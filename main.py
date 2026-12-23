#!/usr/bin/env python3
"""Corgi astronaut slurping ramen in zero gravity.

Pure standard library: a tiny scanline rasteriser paints the scene into a
1024x1024 RGB buffer and writes it as a PNG to /output/entry.png
(or ./entry.png when /output is not writable, for local runs).
Deterministic: same bytes on every run.
"""

import math
import os
import struct
import zlib

W = H = 1024
buf = bytearray(W * H * 3)


def px(x, y, colour):
    if 0 <= x < W and 0 <= y < H:
        i = (y * W + x) * 3
        buf[i:i + 3] = bytes(colour)


def blend(x, y, colour, alpha):
    if 0 <= x < W and 0 <= y < H:
        i = (y * W + x) * 3
        for k in range(3):
            buf[i + k] = int(buf[i + k] * (1 - alpha) + colour[k] * alpha)


def rect(x0, y0, x1, y1, colour):
    for y in range(max(0, y0), min(H, y1)):
        row = y * W * 3
        for x in range(max(0, x0), min(W, x1)):
            i = row + x * 3
            buf[i:i + 3] = bytes(colour)


def ellipse(cx, cy, rx, ry, colour, alpha=1.0):
    for y in range(int(cy - ry), int(cy + ry) + 1):
        t = (y - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        for x in range(int(cx - dx), int(cx + dx) + 1):
            if alpha >= 1:
                px(x, y, colour)
            else:
                blend(x, y, colour, alpha)


def circle(cx, cy, r, colour, alpha=1.0):
    ellipse(cx, cy, r, r, colour, alpha)


def ring(cx, cy, r, width, colour):
    for y in range(int(cy - r - width), int(cy + r + width) + 1):
        for x in range(int(cx - r - width), int(cx + r + width) + 1):
            d = math.hypot(x - cx, y - cy)
            if r - width / 2 <= d <= r + width / 2:
                px(x, y, colour)


def polygon(points, colour):
    ys = [p[1] for p in points]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        n = len(points)
        for i in range(n):
            x0, y0 = points[i]
            x1, y1 = points[(i + 1) % n]
            if (y0 <= y < y1) or (y1 <= y < y0):
                nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            for x in range(int(nodes[i]), int(nodes[i + 1]) + 1):
                px(x, y, colour)


def line(x0, y0, x1, y1, width, colour):
    steps = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
    for s in range(steps + 1):
        t = s / steps
        circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, width / 2, colour)


def arc(cx, cy, r, a0, a1, width, colour):
    steps = int(abs(a1 - a0) * r) + 1
    for s in range(steps + 1):
        a = a0 + (a1 - a0) * s / steps
        circle(cx + r * math.cos(a), cy + r * math.sin(a), width / 2, colour)


def wavy(x0, y0, x1, y1, waves, amp, width, colour):
    steps = 90
    for s in range(steps + 1):
        t = s / steps
        x = x0 + (x1 - x0) * t + math.sin(t * waves * 6.283) * amp * (1 - t * 0.4)
        y = y0 + (y1 - y0) * t
        circle(x, y, width / 2, colour)


# 5x7 pixel font, only the glyphs the caption needs
FONT = {
    "A": [0x7E, 0x11, 0x11, 0x11, 0x7E], "C": [0x3E, 0x41, 0x41, 0x41, 0x22],
    "E": [0x7F, 0x49, 0x49, 0x49, 0x41], "G": [0x3E, 0x41, 0x49, 0x49, 0x7A],
    "I": [0x00, 0x41, 0x7F, 0x41, 0x00], "L": [0x7F, 0x40, 0x40, 0x40, 0x40],
    "M": [0x7F, 0x02, 0x0C, 0x02, 0x7F], "N": [0x7F, 0x04, 0x08, 0x10, 0x7F],
    "O": [0x3E, 0x41, 0x41, 0x41, 0x3E], "P": [0x7F, 0x09, 0x09, 0x09, 0x06],
    "R": [0x7F, 0x09, 0x19, 0x29, 0x46], "S": [0x46, 0x49, 0x49, 0x49, 0x31],
    "T": [0x01, 0x01, 0x7F, 0x01, 0x01], "U": [0x3F, 0x40, 0x40, 0x40, 0x3F],
    "V": [0x1F, 0x20, 0x40, 0x20, 0x1F], "Y": [0x07, 0x08, 0x70, 0x08, 0x07],
    "Z": [0x61, 0x51, 0x49, 0x45, 0x43], "0": [0x3E, 0x51, 0x49, 0x45, 0x3E],
    "1": [0x00, 0x42, 0x7F, 0x40, 0x00], ":": [0x00, 0x36, 0x36, 0x00, 0x00],
    "!": [0x00, 0x00, 0x5F, 0x00, 0x00], " ": [0, 0, 0, 0, 0],
    "-": [0x08, 0x08, 0x08, 0x08, 0x08], ",": [0x00, 0x50, 0x30, 0x00, 0x00],
}


def text(x, y, s, scale, colour):
    cx = x
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[" "])
        for col in range(5):
            for row in range(7):
                if glyph[col] >> row & 1:
                    rect(cx + col * scale, y + row * scale,
                         cx + (col + 1) * scale - 1, y + (row + 1) * scale - 1, colour)
        cx += 6 * scale
    return cx - x


def paint():
    # deep-space gradient + stars
    for y in range(H):
        t = y / H
        colour = (int(10 + 26 * t), int(14 + 22 * t), int(46 + 44 * (1 - t)))
        rect(0, y, W, y + 1, colour)
    seed = 20261223
    for _ in range(260):
        seed = (seed * 1664525 + 1013904223) % 2**32
        x, y = seed % W, (seed >> 10) % H
        r = 1 + (seed >> 20) % 3
        circle(x, y, r, (255, 250, 220) if seed % 4 else (170, 210, 255))
    # a small ringed planet, top left
    circle(120, 130, 46, (240, 180, 110))
    ellipse(120, 140, 84, 20, (255, 220, 160))
    circle(120, 130, 46, (240, 180, 110))
    ellipse(104, 116, 30, 16, (255, 205, 140))

    # round window with Earth, right side
    wx, wy, wr = 745, 320, 238
    circle(wx, wy, wr + 26, (90, 100, 120))
    circle(wx, wy, wr + 12, (160, 172, 190))
    circle(wx, wy, wr, (52, 130, 220))
    for cx, cy, rx, ry in [(660, 250, 90, 52), (800, 360, 110, 64),
                           (700, 430, 70, 40), (850, 210, 56, 34)]:
        ellipse(cx, cy, rx, ry, (86, 190, 110))
        ellipse(cx - rx // 3, cy - ry // 3, rx // 2, ry // 2, (120, 215, 140))
    for cx, cy, rx in [(640, 330, 90), (820, 280, 110), (740, 470, 80), (880, 420, 60)]:
        ellipse(cx, cy, rx, 20, (255, 255, 255), 0.85)
        ellipse(cx + 30, cy - 16, rx // 2, 16, (255, 255, 255), 0.8)
    # clip anything Earth-coloured that spilled past the window rim
    ring(wx, wy, wr + 6, 26, (170, 182, 200))
    for k in range(12):
        a = k * 6.283 / 12
        circle(wx + (wr + 14) * math.cos(a), wy + (wr + 14) * math.sin(a), 8, (70, 80, 100))
    ellipse(wx - 90, wy - 110, 90, 42, (255, 255, 255), 0.20)  # glass shine

    # --- corgi astronaut, centre left ---
    # backpack + life-support hose
    rect(150, 520, 250, 760, (200, 210, 225))
    rect(168, 545, 232, 610, (255, 120, 90))
    circle(200, 680, 26, (90, 200, 230))
    wavy(250, 560, 330, 500, 2, 16, 15, (150, 160, 180))
    # suit body, belly, belt, mission patch
    ellipse(425, 650, 185, 165, (245, 247, 250))
    ellipse(425, 685, 128, 112, (225, 232, 242))
    rect(300, 742, 550, 772, (255, 150, 60))
    rect(398, 736, 452, 778, (90, 100, 120))
    circle(330, 600, 30, (255, 90, 90))
    circle(330, 600, 21, (255, 210, 90))
    text(318, 588, "1", 4, (160, 40, 40))
    # short legs + boots, kicking in zero-G
    line(350, 790, 300, 885, 62, (245, 247, 250))
    line(505, 790, 575, 870, 62, (245, 247, 250))
    ellipse(292, 902, 52, 30, (255, 120, 90))
    ellipse(588, 888, 52, 30, (255, 120, 90))
    # waving left arm, chopstick right arm
    line(285, 610, 185, 500, 56, (245, 247, 250))
    circle(178, 488, 36, (255, 190, 130))
    line(560, 620, 665, 585, 56, (245, 247, 250))
    circle(678, 582, 34, (255, 190, 130))

    # head inside the helmet
    hx, hy = 425, 415
    polygon([(330, 350), (300, 215), (405, 300)], (232, 150, 80))   # ears
    polygon([(520, 350), (552, 215), (448, 300)], (232, 150, 80))
    polygon([(338, 335), (322, 252), (385, 300)], (255, 190, 175))
    polygon([(514, 335), (530, 252), (468, 300)], (255, 190, 175))
    circle(hx, hy, 138, (245, 170, 95))
    ellipse(hx, hy + 62, 88, 66, (255, 244, 228))                    # muzzle
    ellipse(hx - 92, hy + 34, 30, 20, (255, 160, 160))               # cheeks
    ellipse(hx + 92, hy + 34, 30, 20, (255, 160, 160))
    arc(hx - 56, hy - 8, 26, 3.35, 6.05, 11, (60, 38, 24))           # happy eyes
    arc(hx + 56, hy - 8, 26, 3.35, 6.05, 11, (60, 38, 24))
    ellipse(hx, hy + 34, 27, 19, (60, 38, 24))                       # nose
    ellipse(hx - 8, hy + 28, 9, 6, (255, 255, 255))
    arc(hx, hy + 52, 44, 0.25, 2.9, 10, (60, 38, 24))                # open smile
    ellipse(hx, hy + 96, 30, 22, (255, 130, 160))                    # tongue
    # helmet glass + rim + shine
    circle(hx, hy, 168, (170, 225, 255), 0.14)
    ring(hx, hy, 168, 17, (200, 212, 228))
    arc(hx, hy, 150, 3.7, 4.9, 13, (255, 255, 255))
    rect(hx - 95, hy + 150, hx + 95, hy + 182, (200, 212, 228))      # collar

    # --- floating ramen bowl, lower right ---
    bx, by = 745, 700
    ellipse(bx, by + 118, 150, 26, (30, 40, 80), 0.5)                # soft shadow
    polygon([(bx - 165, by), (bx + 165, by), (bx + 105, by + 118),
             (bx - 105, by + 118)], (220, 60, 60))
    polygon([(bx - 165, by), (bx + 165, by), (bx + 152, by + 34),
             (bx - 152, by + 34)], (255, 244, 228))
    ellipse(bx, by, 165, 40, (255, 190, 90))                         # broth
    ellipse(bx, by - 4, 140, 30, (255, 215, 130))
    for dx in (-90, -45, 0, 45, 90):                                 # noodle swirls
        arc(bx + dx, by - 6, 24, 0.2, 5.6, 9, (255, 232, 150))
    circle(bx - 88, by - 16, 30, (255, 252, 240))                     # egg
    circle(bx - 88, by - 16, 16, (255, 180, 60))
    circle(bx + 96, by - 14, 27, (255, 252, 250))                     # narutomaki
    arc(bx + 96, by - 14, 15, 0, 5.2, 8, (255, 130, 175))
    ellipse(bx + 20, by - 22, 34, 14, (90, 190, 110))                 # greens
    # noodles escaping upward toward the corgi's mouth
    for dx, waves in [(-30, 3), (0, 4), (30, 3)]:
        wavy(bx + dx, by - 30, hx + 120 + dx // 2, hy + 105, waves, 20, 11,
             (255, 232, 150))
    wavy(bx + 60, by - 40, bx + 150, by - 230, 3, 24, 10, (255, 232, 150))
    circle(bx + 152, by - 242, 13, (255, 215, 130))                  # broth droplet
    circle(bx - 190, by - 90, 10, (255, 215, 130))
    circle(bx + 205, by - 60, 8, (255, 215, 130))
    # chopsticks from paw to noodles
    line(678, 582, bx - 6, by - 78, 11, (150, 95, 50))
    line(692, 606, bx + 34, by - 70, 11, (170, 110, 60))
    # steam curls (they drift sideways in zero-G)
    for dx in (-70, 10, 80):
        wavy(bx + dx, by - 70, bx + dx - 46, by - 185, 2, 15, 8, (220, 235, 255))

    # caption
    rect(0, H - 92, W, H, (12, 18, 44))
    msg = "ZERO-G RAMEN: NOODLES 1, GRAVITY 0!"
    scale = 5
    width = len(msg) * 6 * scale
    text((W - width) // 2, H - 68, msg, scale, (255, 220, 130))


def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw += buf[y * W * 3:(y + 1) * W * 3]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    paint()
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
        size = write_png(out)
    except OSError:
        out = "entry.png"
        size = write_png(out)
    print(f"wrote {out} ({size} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
