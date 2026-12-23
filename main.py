#!/usr/bin/env python3
"""Zero-G ramen: a corgi astronaut slurping noodles in orbit.

The picture is painted from scratch into an RGB pixel buffer using only
the Python standard library, then encoded as a 1024x1024 PNG with
zlib/struct.  No image assets, no third-party packages, and the output
is byte-identical on every run (all randomness comes from a seeded
linear congruential generator).

Usage:  python3 main.py [output-path]     (default /output/entry.png)
"""

import math
import os
import struct
import sys
import zlib

SIZE = 1024

# ---------------------------------------------------------------- palette
INK = (43, 30, 38)
CREAM = (255, 243, 222)
TAN = (240, 166, 94)
TAN_DARK = (205, 122, 62)
PINK = (255, 168, 178)
SUIT = (246, 248, 252)
SUIT_SHADE = (214, 224, 238)
METAL = (178, 190, 208)
METAL_DARK = (96, 108, 130)
ORANGE = (255, 138, 61)
RED = (214, 58, 64)
BROTH = (255, 196, 96)
NOODLE = (255, 233, 158)
NOODLE_EDGE = (232, 178, 84)
BROWN = (146, 92, 48)
GREEN = (92, 196, 116)
GLASS = (168, 222, 255)
WHITE = (255, 255, 255)


# ----------------------------------------------------------------- canvas
class Canvas:
    """A tiny RGB rasteriser: filled shapes, thick strokes, alpha, clip."""

    def __init__(self, size=SIZE):
        self.size = size
        self.pixels = bytearray(size * size * 3)

    # -- low level ------------------------------------------------------
    def _offset(self, x, y, clip):
        if not (0 <= x < self.size and 0 <= y < self.size):
            return -1
        if clip is not None:
            cx, cy, r = clip
            if (x - cx) ** 2 + (y - cy) ** 2 > r * r:
                return -1
        return (y * self.size + x) * 3

    def put(self, x, y, colour, alpha=1.0, clip=None):
        i = self._offset(int(x), int(y), clip)
        if i < 0:
            return
        if alpha >= 1.0:
            self.pixels[i:i + 3] = bytes(colour)
        else:
            keep = 1.0 - alpha
            for k in range(3):
                self.pixels[i + k] = int(self.pixels[i + k] * keep
                                         + colour[k] * alpha)

    def hline(self, x0, x1, y, colour, alpha=1.0, clip=None):
        for x in range(int(x0), int(x1) + 1):
            self.put(x, y, colour, alpha, clip)

    # -- filled shapes --------------------------------------------------
    def rect(self, x0, y0, x1, y1, colour, alpha=1.0):
        for y in range(int(y0), int(y1) + 1):
            self.hline(x0, x1, y, colour, alpha)

    def ellipse(self, cx, cy, rx, ry, colour, alpha=1.0, clip=None):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1.0:
                continue
            half = rx * math.sqrt(1.0 - t * t)
            self.hline(cx - half, cx + half, y, colour, alpha, clip)

    def disc(self, cx, cy, r, colour, alpha=1.0, clip=None):
        self.ellipse(cx, cy, r, r, colour, alpha, clip)

    def ring(self, cx, cy, r, width, colour, alpha=1.0):
        outer = r + width / 2.0
        for y in range(int(cy - outer), int(cy + outer) + 1):
            for x in range(int(cx - outer), int(cx + outer) + 1):
                if abs(math.hypot(x - cx, y - cy) - r) <= width / 2.0:
                    self.put(x, y, colour, alpha)

    def polygon(self, points, colour, alpha=1.0):
        top = int(min(p[1] for p in points))
        bottom = int(max(p[1] for p in points))
        edges = list(zip(points, points[1:] + points[:1]))
        for y in range(top, bottom + 1):
            crossings = []
            for (ax, ay), (bx, by) in edges:
                if (ay <= y < by) or (by <= y < ay):
                    crossings.append(ax + (y - ay) * (bx - ax) / (by - ay))
            crossings.sort()
            for i in range(0, len(crossings) - 1, 2):
                self.hline(crossings[i], crossings[i + 1], y, colour, alpha)

    # -- strokes --------------------------------------------------------
    def capsule(self, x0, y0, x1, y1, width, colour, alpha=1.0):
        """A thick line segment with round caps."""
        steps = max(1, int(math.hypot(x1 - x0, y1 - y0)))
        for s in range(steps + 1):
            t = s / steps
            self.disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                      width / 2.0, colour, alpha)

    def arc(self, cx, cy, r, start_deg, end_deg, width, colour, alpha=1.0):
        steps = max(2, int(abs(end_deg - start_deg) * r / 57.3))
        for s in range(steps + 1):
            a = math.radians(start_deg + (end_deg - start_deg) * s / steps)
            self.disc(cx + r * math.cos(a), cy + r * math.sin(a),
                      width / 2.0, colour, alpha)

    def bezier(self, p0, p1, p2, p3, width, colour, alpha=1.0):
        """Cubic Bezier stroke, sampled densely enough to stay smooth."""
        steps = 140
        for s in range(steps + 1):
            t = s / steps
            u = 1.0 - t
            x = (u ** 3 * p0[0] + 3 * u * u * t * p1[0]
                 + 3 * u * t * t * p2[0] + t ** 3 * p3[0])
            y = (u ** 3 * p0[1] + 3 * u * u * t * p1[1]
                 + 3 * u * t * t * p2[1] + t ** 3 * p3[1])
            self.disc(x, y, width / 2.0, colour, alpha)


# ------------------------------------------------------------- pixel font
# 5x7 glyphs as row strings; only what the caption needs.
GLYPHS = {
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "G": (".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."),
    "I": (".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "!": ("..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."),
    " ": (".....",) * 7,
}


def draw_text(c, x, y, message, scale, colour):
    cursor = x
    for ch in message:
        glyph = GLYPHS.get(ch, GLYPHS[" "])
        for row, line in enumerate(glyph):
            for col, mark in enumerate(line):
                if mark == "#":
                    c.rect(cursor + col * scale, y + row * scale,
                           cursor + (col + 1) * scale - 1,
                           y + (row + 1) * scale - 1, colour)
        cursor += 6 * scale
    return cursor - x - scale  # drawn width, minus trailing gap


# ------------------------------------------------------------------ scene
def backdrop(c):
    """Deep-space gradient, nebula wash, stars, a ringed planet."""
    for y in range(SIZE):
        t = y / SIZE
        c.rect(0, y, SIZE - 1, y,
               (int(9 + 30 * t), int(13 + 20 * t), int(48 + 40 * (1 - t))))
    c.ellipse(210, 830, 330, 150, (86, 52, 150), alpha=0.30)
    c.ellipse(880, 880, 300, 140, (26, 110, 140), alpha=0.28)
    c.ellipse(560, 90, 360, 110, (120, 60, 160), alpha=0.20)

    seed = 987654321
    for _ in range(320):
        seed = (seed * 1664525 + 1013904223) % 2 ** 32
        x, y = seed % SIZE, (seed >> 9) % SIZE
        radius = 1 + (seed >> 21) % 3
        tint = (255, 248, 214) if seed % 4 else (168, 208, 255)
        c.disc(x, y, radius, tint)
        if seed % 17 == 0:  # occasional sparkle cross
            c.capsule(x - 9, y, x + 9, y, 2, tint, alpha=0.8)
            c.capsule(x, y - 9, x, y + 9, 2, tint, alpha=0.8)

    # ringed planet, top-left corner
    c.ellipse(118, 132, 92, 22, (255, 216, 158))
    c.disc(118, 122, 48, (242, 178, 108))
    c.ellipse(100, 106, 30, 15, (255, 206, 142))
    c.ellipse(136, 140, 26, 12, (222, 150, 88))
    c.arc(118, 132, 80, 8, 172, 9, (255, 228, 180))


def earth_window(c):
    """Round station window, top right, Earth turning below."""
    wx, wy, wr = 772, 252, 178
    c.disc(wx, wy, wr + 24, METAL_DARK)
    c.disc(wx, wy, wr + 11, METAL)
    c.disc(wx, wy, wr, (54, 132, 222))
    clip = (wx, wy, wr)
    for cx, cy, rx, ry in [(690, 190, 86, 48), (828, 300, 104, 60),
                           (716, 356, 66, 38), (862, 158, 52, 30)]:
        c.ellipse(cx, cy, rx, ry, (88, 192, 112), clip=clip)
        c.ellipse(cx - rx // 3, cy - ry // 3, rx // 2, ry // 2,
                  (126, 218, 142), clip=clip)
    for cx, cy, rx in [(672, 268, 84), (848, 222, 100),
                       (762, 392, 76), (896, 348, 54)]:
        c.ellipse(cx, cy, rx, 18, WHITE, alpha=0.85, clip=clip)
        c.ellipse(cx + 28, cy - 15, rx // 2, 14, WHITE, alpha=0.8, clip=clip)
    c.ring(wx, wy, wr + 5, 22, (196, 208, 224))
    for k in range(12):  # rivets around the rim
        a = k * math.tau / 12
        c.disc(wx + (wr + 13) * math.cos(a), wy + (wr + 13) * math.sin(a),
               7, METAL_DARK)
    c.ellipse(wx - 78, wy - 96, 82, 36, WHITE, alpha=0.20, clip=clip)


def corgi(c):
    """The astronaut: backpack, suit, kicking legs, helmeted head."""
    # life-support backpack and its hose up to the helmet
    c.rect(148, 548, 252, 782, (204, 214, 228))
    c.rect(166, 572, 234, 640, ORANGE)
    c.disc(200, 700, 27, (96, 202, 232))
    c.disc(200, 700, 15, (190, 238, 252))
    c.rect(166, 748, 234, 764, METAL_DARK)
    c.bezier((252, 580), (310, 540), (300, 480), (330, 452),
             16, (156, 168, 188))

    # fluffy tail peeking out behind the suit
    c.ellipse(596, 742, 46, 34, CREAM)

    # kicking legs and boots (zero-G has no floor to stand on)
    c.capsule(338, 812, 262, 902, 60, SUIT)
    c.capsule(502, 818, 592, 886, 60, SUIT)
    c.ellipse(248, 916, 54, 30, ORANGE)
    c.ellipse(610, 898, 54, 30, ORANGE)
    c.rect(200, 934, 296, 944, RED)
    c.rect(562, 916, 658, 926, RED)

    # suit body, belly panel, belt, chest controls
    c.ellipse(412, 688, 198, 172, SUIT)
    c.ellipse(412, 716, 132, 116, SUIT_SHADE)
    c.rect(306, 748, 518, 780, ORANGE)
    c.rect(386, 742, 438, 786, METAL_DARK)
    c.rect(322, 596, 402, 668, (228, 236, 246))
    for i, tint in enumerate([RED, (96, 202, 232), GREEN]):
        c.disc(342 + i * 26, 618, 9, tint)
    c.rect(334, 640, 390, 652, METAL_DARK)

    # waving left arm; right arm reaches for the chopsticks
    c.capsule(272, 636, 158, 516, 58, SUIT)
    c.disc(150, 502, 37, TAN)
    for dx in (-18, 0, 18):  # toe beans on the waving paw
        c.disc(150 + dx, 482, 8, PINK)
    c.ellipse(150, 514, 15, 11, PINK)
    c.capsule(552, 648, 648, 592, 58, SUIT)
    c.disc(660, 586, 35, TAN)

    # ---- head inside the helmet ----
    hx, hy = 402, 402
    c.polygon([(326, 338), (314, 248), (396, 300)], TAN)       # ears
    c.polygon([(478, 338), (492, 248), (410, 300)], TAN)
    c.polygon([(334, 322), (328, 272), (382, 302)], PINK)      # inner ears
    c.polygon([(470, 322), (478, 272), (424, 302)], PINK)
    c.disc(hx, hy, 140, TAN)
    c.ellipse(hx, hy - 78, 58, 62, CREAM)                       # forehead blaze
    c.ellipse(hx + 26, hy + 70, 88, 64, CREAM)                  # muzzle
    c.ellipse(hx - 94, hy + 36, 30, 20, PINK)                   # cheeks
    c.ellipse(hx + 104, hy + 30, 26, 18, PINK)
    c.arc(hx - 58, hy - 6, 25, 185, 355, 11, INK)               # happy eyes
    c.arc(hx + 58, hy - 6, 25, 185, 355, 11, INK)
    c.ellipse(hx + 72, hy + 44, 27, 19, INK)                    # nose
    c.ellipse(hx + 64, hy + 38, 9, 6, WHITE)
    c.disc(hx + 58, hy + 98, 17, (120, 44, 52))                 # slurping mouth
    c.ellipse(hx + 58, hy + 108, 12, 8, (255, 130, 160))        # tongue tip

    # helmet glass, rim, shine, collar
    c.disc(hx, hy, 180, GLASS, alpha=0.15)
    c.ring(hx, hy, 180, 18, (204, 216, 232))
    c.arc(hx, hy, 160, 196, 258, 14, WHITE, alpha=0.9)
    c.polygon([(hx - 96, hy + 158), (hx + 96, hy + 158),
               (hx + 78, hy + 196), (hx - 78, hy + 196)], METAL)
    c.disc(hx - 168, hy + 66, 16, ORANGE)                       # helmet lamp
    c.disc(hx - 168, hy + 66, 8, (255, 236, 170))


def ramen(c):
    """Floating bowl, lifted noodle bundle, strands to the corgi's mouth."""
    bx, by = 748, 706
    c.ellipse(bx, by + 140, 158, 24, (16, 24, 60), alpha=0.45)  # soft shadow

    # bowl body, stripe, foot
    c.polygon([(bx - 172, by), (bx + 172, by), (bx + 104, by + 124),
               (bx - 104, by + 124)], RED)
    c.polygon([(bx - 160, by + 36), (bx + 160, by + 36),
               (bx + 146, by + 62), (bx - 146, by + 62)], CREAM)
    c.rect(bx - 62, by + 124, bx + 62, by + 142, (160, 36, 44))
    for dx in (-96, -48, 0, 48, 96):                            # bowl pattern
        c.disc(bx + dx, by + 92, 11, (255, 214, 120))

    # broth surface and toppings
    c.ellipse(bx, by, 172, 42, BROTH)
    c.ellipse(bx, by - 5, 146, 31, (255, 216, 132))
    for dx in (-104, -58, 58, 104):
        c.arc(bx + dx, by - 8, 23, 15, 330, 9, NOODLE)
    c.disc(bx - 92, by - 18, 30, (255, 252, 240))               # egg half
    c.disc(bx - 92, by - 18, 16, (255, 176, 56))
    c.disc(bx + 100, by - 16, 27, WHITE)                        # narutomaki
    c.arc(bx + 100, by - 16, 15, 0, 300, 8, (255, 130, 175))
    c.ellipse(bx + 18, by - 26, 36, 14, GREEN)                  # greens
    for dx, dy in [(-30, -14), (34, -6), (-140, -4), (142, -2)]:
        c.disc(bx + dx, by + dy, 6, RED)                        # chilli flecks

    # noodle bundle lifted by the chopsticks, strands sagging to the bowl
    tip_x, tip_y = 722, 552
    for i, dx in enumerate((-34, -17, 0, 17, 34)):
        sway = 26 if i % 2 else -26
        c.bezier((tip_x + dx // 2, tip_y + 6),
                 (tip_x + dx + sway, tip_y + 62),
                 (bx + dx - sway, by - 78),
                 (bx + dx, by - 26), 11, NOODLE_EDGE)
        c.bezier((tip_x + dx // 2, tip_y + 6),
                 (tip_x + dx + sway, tip_y + 62),
                 (bx + dx - sway, by - 78),
                 (bx + dx, by - 26), 7, NOODLE)

    # the slurp: three strands travelling from the bundle to the mouth
    mouth = (460, 500)
    for lift, sag in [(0, 0), (16, -22), (-14, 20)]:
        c.bezier((tip_x - 8, tip_y + lift),
                 (612, 470 + sag), (540, 556 + sag), mouth,
                 11, NOODLE_EDGE)
        c.bezier((tip_x - 8, tip_y + lift),
                 (612, 470 + sag), (540, 556 + sag), mouth,
                 7, NOODLE)

    # one runaway strand escaping upward, broth spheres in free fall
    c.bezier((bx + 66, by - 34), (bx + 150, by - 120),
             (bx + 96, by - 196), (bx + 168, by - 252), 10, NOODLE)
    c.disc(bx + 176, by - 264, 13, (255, 216, 132))
    c.disc(bx - 206, by - 104, 10, (255, 216, 132))
    c.disc(bx + 214, by - 58, 8, (255, 216, 132))
    c.ring(bx - 168, by - 176, 12, 6, GREEN)                    # floating onion
    c.ring(bx + 196, by - 150, 10, 6, GREEN)

    # chopsticks, paw to noodle bundle
    c.capsule(614, 626, tip_x + 6, tip_y - 4, 11, BROWN)
    c.capsule(632, 648, tip_x + 26, tip_y + 14, 11, (170, 110, 60))

    # steam curls drifting sideways, as steam does without gravity
    for dx in (-76, 4, 84):
        c.bezier((bx + dx, by - 66), (bx + dx - 40, by - 116),
                 (bx + dx + 22, by - 152), (bx + dx - 34, by - 204),
                 8, (222, 236, 255), alpha=0.75)


def caption(c):
    c.rect(0, SIZE - 92, SIZE - 1, SIZE - 1, (12, 18, 46))
    c.rect(0, SIZE - 92, SIZE - 1, SIZE - 86, ORANGE)
    message = "SLURPING IN ORBIT!"
    scale = 5
    width = len(message) * 6 * scale - scale
    draw_text(c, (SIZE - width) // 2, SIZE - 66, message, scale,
              (255, 222, 138))


def floating_extras(c):
    """Second-pass details: paw-print trail, orbiting spoon, mission patch."""
    # faint paw prints drifting away from the kicking boots
    for cx, cy, s in [(168, 872, 1.0), (104, 792, 0.85), (64, 700, 0.7)]:
        c.ellipse(cx, cy, int(17 * s), int(13 * s), GLASS, alpha=0.35)
        for dx, dy in [(-19, -14), (-7, -20), (7, -20), (19, -14)]:
            c.disc(cx + int(dx * s), cy + int(dy * s), max(3, int(6 * s)),
                   GLASS, alpha=0.35)

    # a spoon that has escaped and is slowly orbiting the bowl
    c.capsule(884, 512, 946, 448, 10, METAL)
    c.ellipse(958, 434, 24, 32, (214, 224, 238))
    c.ellipse(958, 434, 15, 22, METAL)
    c.arc(958, 434, 40, 300, 60, 4, GLASS, alpha=0.7)  # orbit hint

    # mission patch on the suit's shoulder: tiny bowl over a star
    px, py = 300, 700
    c.disc(px, py, 34, RED)
    c.disc(px, py, 27, (24, 34, 78))
    c.polygon([(px - 17, py - 2), (px + 17, py - 2),
               (px + 10, py + 13), (px - 10, py + 13)], CREAM)
    c.ellipse(px, py - 2, 17, 5, BROTH)
    c.bezier((px - 6, py - 4), (px - 12, py - 16),
             (px + 8, py - 18), (px + 4, py - 8), 4, NOODLE)
    c.disc(px + 14, py - 16, 4, (255, 222, 138))


def paint():
    c = Canvas()
    backdrop(c)
    earth_window(c)
    corgi(c)
    ramen(c)
    floating_extras(c)
    caption(c)
    return c


# -------------------------------------------------------------------- PNG
def encode_png(c, path):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)  # filter type: none
        raw += c.pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main(argv):
    canvas = paint()
    out = argv[1] if len(argv) > 1 else "/output/entry.png"
    try:
        parent = os.path.dirname(out)
        if parent:
            os.makedirs(parent, exist_ok=True)
        size = encode_png(canvas, out)
    except OSError:
        out = "entry.png"  # local fallback when /output is unavailable
        size = encode_png(canvas, out)
    print(f"wrote {out} ({size} bytes, {SIZE}x{SIZE})")


if __name__ == "__main__":
    main(sys.argv)
