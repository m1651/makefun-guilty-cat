#!/usr/bin/env python3
"""Caught Red-Handed: The Guilty Cat.

A tiny self-contained cartoon renderer. It draws one 1024x1024 PNG of a
very guilty orange tabby sitting next to the coffee mug it definitely
did not knock over. Pure standard library only: shapes are rasterised
onto an RGB pixel buffer at 2x supersampling, box-downscaled, and the
PNG is encoded with zlib/struct. No fonts, no image libraries, no
network -- it runs anywhere python3 does.

Output path defaults to /output/entry.png and can be overridden with
the OUTPUT_PATH environment variable (handy for local testing).
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor while drawing

# ---------------------------------------------------------------- palette
OUTLINE = (74, 44, 23)        # warm dark brown, used for every outline
WALL = (247, 227, 195)        # warm kitchen cream
WALL_SHADE = (240, 213, 171)
TABLE = (176, 122, 69)        # wood
TABLE_DARK = (143, 94, 51)
TABLE_LINE = (124, 79, 42)
SKY = (191, 227, 242)
SUN = (255, 214, 90)
FRAME_WOOD = (120, 76, 44)
PAPER = (255, 248, 230)
CAT = (244, 155, 66)          # orange tabby
CAT_DARK = (217, 119, 42)     # stripes
CAT_LIGHT = (255, 241, 220)   # cream belly / muzzle
PINK = (246, 168, 184)
NOSE = (229, 107, 127)
EYE_WHITE = (255, 255, 255)
PUPIL = (38, 26, 20)
MUG = (46, 140, 158)          # teal mug
MUG_DARK = (33, 106, 122)
COFFEE = (75, 42, 23)
PUDDLE = (90, 52, 30)
PUDDLE_HI = (122, 74, 40)
PRINT = (201, 143, 90)        # coffee-stained paw print
SWEAT = (154, 209, 232)
STEAM = (255, 253, 245)
BANNER = (255, 246, 229)
BLUSH = (249, 198, 165)


class Canvas:
    """An RGB pixel buffer with cartoon shape helpers.

    All public coordinates are in final-image pixels; internally
    everything is multiplied by SS for anti-aliasing.
    """

    def __init__(self, size=SIZE, ss=SS):
        self.ss = ss
        self.w = size * ss
        self.h = size * ss
        self.buf = bytearray(self.w * self.h * 3)

    # -- low level -----------------------------------------------------
    def _span(self, y, x0, x1, color):
        """Fill a horizontal run on row y (buffer coordinates)."""
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        self.buf[i:i + n * 3] = bytes(color) * n

    def _blend_px(self, x, y, color, alpha):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            inv = 255 - alpha
            self.buf[i] = (color[0] * alpha + self.buf[i] * inv) // 255
            self.buf[i + 1] = (color[1] * alpha + self.buf[i + 1] * inv) // 255
            self.buf[i + 2] = (color[2] * alpha + self.buf[i + 2] * inv) // 255

    # -- shapes --------------------------------------------------------
    def rect(self, x0, y0, x1, y1, color):
        s = self.ss
        for y in range(int(y0 * s), int(y1 * s)):
            self._span(y, int(x0 * s), int(x1 * s) - 1, color)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        s = self.ss
        cx, cy, rx, ry = cx * s, cy * s, rx * s, ry * s
        if rot == 0.0:
            for y in range(int(cy - ry), int(cy + ry) + 1):
                t = (y - cy) / ry
                if abs(t) > 1.0:
                    continue
                dx = rx * math.sqrt(1.0 - t * t)
                self._span(y, int(cx - dx), int(cx + dx), color)
        else:
            cosr, sinr = math.cos(rot), math.sin(rot)
            ex = math.hypot(rx * cosr, ry * sinr)
            ey = math.hypot(rx * sinr, ry * cosr)
            raw, buf, w = bytes(color), self.buf, self.w
            for y in range(int(cy - ey), int(cy + ey) + 1):
                if not 0 <= y < self.h:
                    continue
                row = y * w * 3
                for x in range(int(cx - ex), int(cx + ex) + 1):
                    if not 0 <= x < w:
                        continue
                    dx, dy = x - cx, y - cy
                    lx = dx * cosr + dy * sinr
                    ly = -dx * sinr + dy * cosr
                    if (lx / rx) ** 2 + (ly / ry) ** 2 <= 1.0:
                        i = row + x * 3
                        buf[i:i + 3] = raw

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def outlined_ellipse(self, cx, cy, rx, ry, color, rot=0.0, o=5):
        self.ellipse(cx, cy, rx + o, ry + o, OUTLINE, rot)
        self.ellipse(cx, cy, rx, ry, color, rot)

    def polygon(self, points, color, alpha=255):
        s = self.ss
        pts = [(x * s, y * s) for x, y in points]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                x0, x1 = int(nodes[i]), int(nodes[i + 1])
                if alpha == 255:
                    self._span(y, x0, x1, color)
                else:
                    for x in range(x0, x1 + 1):
                        self._blend_px(x, y, color, alpha)

    def outlined_polygon(self, points, color, o=6):
        cx = sum(p[0] for p in points) / len(points)
        cy = sum(p[1] for p in points) / len(points)
        grown = []
        for x, y in points:
            d = math.hypot(x - cx, y - cy) or 1.0
            grown.append((x + (x - cx) / d * o, y + (y - cy) / d * o))
        self.polygon(grown, OUTLINE)
        self.polygon(points, color)

    def capsule(self, p0, p1, width, color):
        """A thick line with round caps."""
        s = self.ss
        x0, y0 = p0[0] * s, p0[1] * s
        x1, y1 = p1[0] * s, p1[1] * s
        r = width * s / 2.0
        dx, dy = x1 - x0, y1 - y0
        length2 = dx * dx + dy * dy or 1.0
        raw, buf, w = bytes(color), self.buf, self.w
        for y in range(int(min(y0, y1) - r), int(max(y0, y1) + r) + 1):
            if not 0 <= y < self.h:
                continue
            row = y * w * 3
            for x in range(int(min(x0, x1) - r), int(max(x0, x1) + r) + 1):
                if not 0 <= x < w:
                    continue
                t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / length2))
                px, py = x0 + t * dx, y0 + t * dy
                if (x - px) ** 2 + (y - py) ** 2 <= r * r:
                    i = row + x * 3
                    buf[i:i + 3] = raw

    def outlined_capsule(self, p0, p1, width, color, o=5):
        self.capsule(p0, p1, width + 2 * o, OUTLINE)
        self.capsule(p0, p1, width, color)

    def polyline(self, points, width, color):
        for i in range(len(points) - 1):
            self.capsule(points[i], points[i + 1], width, color)

    def rounded_rect(self, cx, cy, w, h, r, color, rot=0.0):
        s = self.ss
        cx, cy = cx * s, cy * s
        hw, hh, r = w * s / 2.0, h * s / 2.0, r * s
        cosr, sinr = math.cos(rot), math.sin(rot)
        ex = abs(hw * cosr) + abs(hh * sinr)
        ey = abs(hw * sinr) + abs(hh * cosr)
        raw, buf, w = bytes(color), self.buf, self.w
        for y in range(int(cy - ey), int(cy + ey) + 1):
            if not 0 <= y < self.h:
                continue
            row = y * w * 3
            for x in range(int(cx - ex), int(cx + ex) + 1):
                if not 0 <= x < w:
                    continue
                dx, dy = x - cx, y - cy
                lx = abs(dx * cosr + dy * sinr) - (hw - r)
                ly = abs(-dx * sinr + dy * cosr) - (hh - r)
                sdf = math.hypot(max(lx, 0.0), max(ly, 0.0)) + min(max(lx, ly), 0.0) - r
                if sdf <= 0.0:
                    i = row + x * 3
                    buf[i:i + 3] = raw

    def outlined_rounded_rect(self, cx, cy, w, h, r, color, rot=0.0, o=5):
        self.rounded_rect(cx, cy, w + 2 * o, h + 2 * o, r + o, OUTLINE, rot)
        self.rounded_rect(cx, cy, w, h, r, color, rot)

    def annulus_sector(self, cx, cy, r, thickness, a0, a1, color, rot=0.0):
        s = self.ss
        cx, cy, r = cx * s, cy * s, r * s
        half = thickness * s / 2.0
        ext = r + half
        raw, buf, w = bytes(color), self.buf, self.w
        lo, hi = a0 % (2 * math.pi), a1 % (2 * math.pi)
        for y in range(int(cy - ext), int(cy + ext) + 1):
            if not 0 <= y < self.h:
                continue
            row = y * w * 3
            for x in range(int(cx - ext), int(cx + ext) + 1):
                if not 0 <= x < w:
                    continue
                dx, dy = x - cx, y - cy
                dist = math.hypot(dx, dy)
                if abs(dist - r) > half:
                    continue
                ang = (math.atan2(dy, dx) - rot) % (2 * math.pi)
                inside = lo <= ang <= hi if lo <= hi else (ang >= lo or ang <= hi)
                if inside:
                    i = row + x * 3
                    buf[i:i + 3] = raw

    def teardrop(self, cx, cy, r, color, tilt=0.0):
        """A droplet: round bottom, pointy top, optionally tilted."""
        pts = []
        for i in range(25):
            t = i / 24.0 * 2 * math.pi
            # radius swells at the bottom, pinches at the top
            rr = r * (0.55 - 0.45 * math.sin(t))
            x = rr * math.cos(t) * 0.78
            y = -rr * math.sin(t) - r * 0.35 * max(0.0, math.sin(t)) ** 3
            pts.append((cx + x * math.cos(tilt) - y * math.sin(tilt),
                        cy + x * math.sin(tilt) + y * math.cos(tilt)))
        self.outlined_polygon(pts, color, o=4)
        self.circle(cx - r * 0.25, cy + r * 0.25, r * 0.22, EYE_WHITE)


# ------------------------------------------------------------- tiny font
# A hand-rolled 5x7 bitmap font, just the glyphs the caption needs.
# Letters are stamped as soft round dots with a little per-letter
# jitter so the caption feels scribbled rather than typeset.
GLYPHS = {
    "a": [".####", "....#", ".####", "#...#", "#...#", "#...#", ".####"],
    "d": ["....#", "....#", ".####", "#...#", "#...#", "#...#", ".####"],
    "e": [".###.", "#...#", "#...#", "#####", "#....", "#...#", ".###."],
    "h": ["#....", "#....", "#.##.", "##..#", "#...#", "#...#", "#...#"],
    "i": ["..#..", ".....", ".##..", "..#..", "..#..", "..#..", ".###."],
    "k": ["#....", "#....", "#..#.", "#.#..", "##...", "#.#..", "#..#."],
    "l": [".#...", ".#...", ".#...", ".#...", ".#...", ".#...", ".###."],
    "r": ["#.##.", "##..#", "#....", "#....", "#....", "#....", "#...."],
    "s": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "t": ["..#..", "..#..", ".###.", "..#..", "..#..", "..#..", "...##"],
    "w": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."],
    "y": ["#...#", "#...#", "#...#", ".####", "....#", "#...#", ".###."],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    " ": ["....."] * 7,
}


def draw_caption(c, text, cx, cy, max_width):
    """Stamp `text` centred on (cx, cy), scaled to fit max_width."""
    advance = 5.9  # glyph units per character, including spacing
    scale = max_width / (advance * len(text))
    dot = scale * 0.66
    total = advance * len(text) * scale
    x = cx - total / 2.0
    for i, ch in enumerate(text):
        glyph = GLYPHS[ch]
        # deterministic wobble so it looks hand-written
        wobble_y = math.sin(i * 2.7) * scale * 0.35
        tilt = math.sin(i * 1.9) * 0.045
        for row, line in enumerate(glyph):
            for col, mark in enumerate(line):
                if mark != "#":
                    continue
                lx = (col - 2) * scale
                ly = (row - 3) * scale
                px = x + 2.5 * scale + lx * math.cos(tilt) - ly * math.sin(tilt)
                py = cy + wobble_y + lx * math.sin(tilt) + ly * math.cos(tilt)
                c.circle(px, py, dot, OUTLINE)
        x += advance * scale


# ------------------------------------------------------------------ scene
def draw_background(c):
    # wall and table
    c.rect(0, 0, SIZE, 662, WALL)
    c.rect(0, 640, SIZE, 662, WALL_SHADE)          # skirting shadow line
    c.rect(0, 662, SIZE, SIZE, TABLE)
    for i, y in enumerate(range(730, SIZE, 92)):   # plank seams
        c.capsule((0, y), (SIZE, y + (6 if i % 2 else -4)), 5, TABLE_LINE)
    for x, y in [(120, 800), (905, 905), (250, 955), (640, 760)]:
        c.ellipse(x, y, 26, 8, TABLE_DARK)         # wood knots

    # window, top right, with morning sun
    c.outlined_rounded_rect(838, 196, 252, 300, 14, SKY)
    c.circle(770, 128, 34, SUN)
    c.ellipse(884, 150, 52, 24, EYE_WHITE)
    c.ellipse(920, 168, 40, 20, EYE_WHITE)
    c.ellipse(806, 262, 66, 26, EYE_WHITE)
    c.capsule((838, 50), (838, 342), 12, PAPER)    # mullions
    c.capsule((716, 196), (960, 196), 12, PAPER)
    c.outlined_rounded_rect(838, 360, 292, 26, 10, PAPER)   # sill
    # a shaft of sunlight falling across the table
    c.polygon([(720, 380), (955, 380), (1024, 880), (560, 880)],
              (255, 236, 170), alpha=70)

    # picture frame, knocked askew (the cat was here too)
    cx, cy, rot = 168, 178, math.radians(9)
    c.rounded_rect(cx, cy, 236, 196, 10, OUTLINE, rot)
    c.rounded_rect(cx, cy, 220, 180, 8, FRAME_WOOD, rot)
    c.rounded_rect(cx, cy, 188, 148, 6, PAPER, rot)
    # little fish portrait inside, tilted with the frame
    def tilt(px, py):
        dx, dy = px - cx, py - cy
        return (cx + dx * math.cos(rot) - dy * math.sin(rot),
                cy + dx * math.sin(rot) + dy * math.cos(rot))
    fish = [tilt(cx - 58, cy), tilt(cx - 6, cy - 34), tilt(cx + 44, cy - 8),
            tilt(cx + 66, cy - 36), tilt(cx + 66, cy + 36), tilt(cx + 44, cy + 8),
            tilt(cx - 6, cy + 34)]
    c.polygon(fish, MUG)
    ex, ey = tilt(cx - 34, cy - 8)
    c.circle(ex, ey, 6, OUTLINE)
    hx, hy = tilt(cx + 30, cy - 52)
    c.circle(hx - 10, hy, 11, NOSE)
    c.circle(hx + 10, hy, 11, NOSE)
    c.polygon([tilt(hx - 19, hy + 4), tilt(hx + 19, hy + 4), tilt(hx, hy + 30)], NOSE)


def draw_puddle(c):
    """The crime scene: a spreading coffee puddle with splashes."""
    cx, cy = 762, 862
    pts = []
    for i in range(40):
        t = i / 40.0 * 2 * math.pi
        wob = 1.0 + 0.16 * math.sin(3 * t + 1.2) + 0.10 * math.sin(5 * t)
        pts.append((cx + 258 * wob * math.cos(t), cy + 94 * wob * math.sin(t)))
    c.polygon([(cx + (x - cx) * 1.035, cy + (y - cy) * 1.06) for x, y in pts], COFFEE)
    c.polygon(pts, PUDDLE)
    # glossy highlights
    c.ellipse(700, 852, 86, 17, PUDDLE_HI, rot=-0.08)
    c.ellipse(852, 902, 58, 12, PUDDLE_HI, rot=0.05)
    c.ellipse(640, 896, 34, 9, PUDDLE_HI)
    # splash droplets flung outward
    for x, y, r in [(512, 838, 11), (548, 796, 8), (612, 782, 7),
                    (978, 820, 10), (946, 768, 7), (700, 958, 9),
                    (880, 962, 7), (486, 884, 7), (1010, 892, 8)]:
        c.circle(x, y, r, PUDDLE)
    # stray coffee beans
    for x, y, rot in [(596, 742, 0.6), (958, 724, -0.4), (906, 952, 1.1),
                      (540, 940, 0.2)]:
        c.ellipse(x, y, 17, 12, COFFEE, rot=rot)
        dx, dy = 13 * math.cos(rot), 13 * math.sin(rot)
        c.capsule((x - dx, y - dy), (x + dx, y + dy), 4, PUDDLE_HI)


def paw_print(c, cx, cy, rot, color=PRINT, scale=1.0):
    def place(dx, dy):
        return (cx + (dx * math.cos(rot) - dy * math.sin(rot)) * scale,
                cy + (dx * math.sin(rot) + dy * math.cos(rot)) * scale)
    px, py = place(0, 8)
    c.ellipse(px, py, 17 * scale, 13 * scale, color, rot=rot)
    for dx, dy in [(-20, -8), (0, -15), (20, -8)]:
        px, py = place(dx, dy)
        c.ellipse(px, py, 8 * scale, 10 * scale, color, rot=rot)


def draw_cat(c):
    # puffed-up tail, spiky with alarm, curling up the left side
    tail_path = [(238, 862), (168, 812), (128, 724), (124, 622),
                 (150, 528), (196, 462)]
    for x, y in tail_path:
        c.circle(x, y, 56, OUTLINE)
    for x, y in tail_path:
        c.circle(x, y, 50, CAT)
    for x, y in tail_path[1:-1:2]:                # tail stripes
        c.capsule((x - 26, y - 14), (x + 22, y + 16), 13, CAT_DARK)
    for x, y, ang in [(104, 660, 2.9), (112, 566, 3.1),
                      (96, 756, 3.3)]:            # small fur spikes
        tip = (x + 36 * math.cos(ang), y + 36 * math.sin(ang))
        c.outlined_polygon([(x - 13, y - 16), (x + 14, y + 13), tip], CAT, o=4)

    # chubby sitting body
    c.outlined_ellipse(408, 692, 236, 218, CAT)
    c.ellipse(408, 738, 142, 152, CAT_LIGHT)       # cream belly
    for x, y, rot in [(232, 640, 0.5), (224, 728, 0.2), (588, 646, -0.5),
                      (594, 734, -0.2)]:           # flank stripes
        dx, dy = 34 * math.cos(rot), 34 * math.sin(rot)
        c.capsule((x - dx, y - dy), (x + dx, y + dy), 17, CAT_DARK)

    # feet planted either side, toes splayed
    for fx in (296, 522):
        c.outlined_ellipse(fx, 896, 88, 44, CAT)
        for tx in (-34, 0, 34):
            c.capsule((fx + tx, 886), (fx + tx, 908), 6, OUTLINE)

    # flattened-back ears (guilt posture)
    c.outlined_polygon([(268, 286), (92, 368), (222, 446)], CAT)
    c.outlined_polygon([(548, 286), (724, 362), (594, 446)], CAT)

    # big round head
    c.outlined_ellipse(408, 418, 208, 198, CAT)
    c.polygon([(218, 336), (128, 372), (218, 424)], PINK)    # inner ears
    c.polygon([(598, 336), (688, 372), (598, 424)], PINK)
    # cheek fluff
    c.outlined_polygon([(216, 500), (150, 548), (232, 580)], CAT, o=4)
    c.outlined_polygon([(600, 500), (666, 548), (584, 580)], CAT, o=4)
    # forehead stripes
    for x, tilt in [(348, -0.25), (408, 0.0), (468, 0.25)]:
        c.capsule((x + tilt * 40, 232), (x, 292), 17, CAT_DARK)
    # cheek stripes
    c.capsule((222, 452), (282, 466), 13, CAT_DARK)
    c.capsule((594, 452), (534, 466), 13, CAT_DARK)

    # ---- the face: huge eyes glancing AWAY from the mug (to the left)
    for ex in (324, 492):
        c.outlined_ellipse(ex, 428, 62, 80, EYE_WHITE)
    for ex in (324, 492):                          # pupils pinned left
        c.circle(ex - 38, 438, 19, PUPIL)
        c.circle(ex - 44, 430, 6, EYE_WHITE)
    # worried raised brows, inner ends up
    c.capsule((262, 336), (372, 308), 13, OUTLINE)
    c.capsule((444, 308), (554, 336), 13, OUTLINE)
    # blush of shame
    c.ellipse(258, 524, 34, 20, BLUSH)
    c.ellipse(558, 524, 34, 20, BLUSH)

    # muzzle, tiny nose, wobbly guilty mouth, tongue peeking out
    c.ellipse(408, 526, 108, 70, CAT_LIGHT)
    c.outlined_polygon([(386, 492), (430, 492), (408, 518)], NOSE, o=3)
    c.polyline([(362, 552), (384, 540), (406, 554), (428, 540), (450, 552)],
               8, OUTLINE)
    c.outlined_ellipse(440, 572, 17, 23, PINK, rot=0.35, o=4)
    c.capsule((434, 556), (448, 584), 4, NOSE)
    # droopy whiskers
    for sx, sign in [(318, -1), (498, 1)]:
        for dy, droop in [(-16, 6), (2, 16), (20, 30)]:
            c.capsule((sx, 516 + dy),
                      (sx + sign * 128, 516 + dy + droop), 5, OUTLINE)

    # paw pressed to chest: "who, me?"
    c.outlined_capsule((298, 656), (346, 692), 72, CAT)
    c.outlined_ellipse(360, 702, 54, 42, CAT, rot=0.35)
    for tx, ty in [(330, 682), (358, 688), (384, 700)]:
        c.capsule((tx, ty), (tx + 6, ty + 18), 6, OUTLINE)

    # the other paw, frozen mid-air where the swat happened
    # (both outline passes first so no seam shows at the elbow)
    c.capsule((578, 646), (642, 578), 88, OUTLINE)
    c.capsule((642, 578), (672, 524), 84, OUTLINE)
    c.capsule((578, 646), (642, 578), 78, CAT)
    c.capsule((642, 578), (672, 524), 74, CAT)
    c.outlined_ellipse(682, 500, 58, 58, CAT)
    c.ellipse(682, 516, 21, 16, PINK)              # main pad
    for tx, ty in [(646, 478), (682, 466), (718, 478)]:
        c.ellipse(tx, ty, 12, 15, PINK)            # toe beans
    # motion lines around the frozen paw
    for x0, y0, x1, y1 in [(682, 424, 682, 398), (758, 464, 792, 440),
                           (744, 416, 774, 388)]:
        c.capsule((x0, y0), (x1, y1), 9, OUTLINE)
    # a coffee drip falling from the guilty paw
    c.teardrop(682, 612, 17, PUDDLE, tilt=0.1)
    c.circle(682, 664, 6, PUDDLE)
    c.ellipse(682, 692, 22, 7, PUDDLE)

    # sweat drops flying off
    c.teardrop(648, 248, 24, SWEAT, tilt=0.7)
    c.teardrop(688, 296, 18, SWEAT, tilt=1.0)
    c.teardrop(318, 178, 20, SWEAT, tilt=-0.7)


def draw_mug(c):
    """The victim: a teal mug on its side, opening toward the cat."""
    cx, cy, rot = 822, 788, math.radians(-14)
    # handle sticking up behind the body
    hx = cx + 6 * math.cos(rot) - (-96) * math.sin(rot)
    hy = cy + 6 * math.sin(rot) + (-96) * math.cos(rot)
    c.annulus_sector(hx, hy, 50, 30, math.pi, 2 * math.pi, OUTLINE, rot=rot)
    c.annulus_sector(hx, hy, 50, 19, math.pi, 2 * math.pi, MUG, rot=rot)
    # body
    c.outlined_rounded_rect(cx, cy, 208, 158, 34, MUG, rot=rot)
    # a cream stripe and a little fish logo on the mug
    def place(dx, dy):
        return (cx + dx * math.cos(rot) - dy * math.sin(rot),
                cy + dx * math.sin(rot) + dy * math.cos(rot))
    sx0, sy0 = place(38, -72)
    sx1, sy1 = place(38, 72)
    c.capsule((sx0, sy0), (sx1, sy1), 20, CAT_LIGHT)
    fx, fy = place(-6, 0)
    c.ellipse(fx, fy, 30, 18, CAT_LIGHT, rot=rot)
    tx, ty = place(30, 0)
    c.polygon([place(18, -16), place(18, 16), (tx + 18, ty)], CAT_LIGHT)
    ex, ey = place(-20, -5)
    c.circle(ex, ey, 4.5, MUG_DARK)
    # open rim facing the cat, last of the coffee dribbling out
    rx, ry = place(-104, 0)
    c.ellipse(rx, ry, 34, 80, OUTLINE, rot=rot)
    c.ellipse(rx, ry, 28, 74, MUG_DARK, rot=rot)
    c.ellipse(rx + 4, ry + 16, 20, 52, COFFEE, rot=rot)
    c.ellipse(rx - 16, ry + 62, 26, 14, PUDDLE, rot=0.4)
    c.teardrop(rx - 30, ry + 84, 13, PUDDLE, tilt=0.5)


def draw_steam(c):
    """Wispy curls still rising off the spilled coffee."""
    for base_x, base_y, phase in [(742, 806, 0.0), (852, 780, 2.1),
                                  (648, 830, 4.0)]:
        pts = []
        for i in range(17):
            t = i / 16.0
            pts.append((base_x + 20 * math.sin(t * 5.2 + phase),
                        base_y - t * 118))
        c.polyline(pts, 9, STEAM)


def draw_scene(c):
    draw_background(c)
    draw_puddle(c)
    draw_cat(c)
    draw_mug(c)
    draw_steam(c)
    # incriminating paw prints trailing from the spill to the cat
    paw_print(c, 692, 842, -0.5)
    paw_print(c, 618, 882, -0.9)
    paw_print(c, 548, 876, -0.4, scale=0.9)
    # caption banner along the bottom
    c.outlined_rounded_rect(512, 962, 940, 84, 30, BANNER)
    draw_caption(c, "...it was already like that.", 512, 962, 900)


# ------------------------------------------------------------------- output
def downscale(canvas):
    """Box-downscale the 2x supersampled buffer to SIZE x SIZE RGB bytes."""
    assert canvas.ss == 2
    w, buf = canvas.w, canvas.buf
    out = bytearray(SIZE * SIZE * 3)
    stride = w * 3
    for y in range(SIZE):
        top = (2 * y) * stride
        bot = top + stride
        o = y * SIZE * 3
        for x in range(SIZE):
            i = top + x * 6
            j = bot + x * 6
            out[o] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3]) >> 2
            out[o + 1] = (buf[i + 1] + buf[i + 4] + buf[j + 1] + buf[j + 4]) >> 2
            out[o + 2] = (buf[i + 2] + buf[i + 5] + buf[j + 2] + buf[j + 5]) >> 2
            o += 3
    return bytes(out)


def encode_png(rgb, size=SIZE):
    """Encode raw RGB bytes as a PNG using only zlib and struct."""
    stride = size * 3
    raw = b"".join(b"\x00" + rgb[y * stride:(y + 1) * stride]
                   for y in range(size))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def main():
    canvas = Canvas()
    draw_scene(canvas)
    png = encode_png(downscale(canvas))
    out_path = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    parent = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(parent, exist_ok=True)
    with open(out_path, "wb") as fh:
        fh.write(png)
    print(f"wrote {out_path} ({len(png)} bytes, {SIZE}x{SIZE})")


if __name__ == "__main__":
    main()
