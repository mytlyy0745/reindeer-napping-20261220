#!/usr/bin/env python3
"""Santa's reindeer caught napping on the job.

A wordless, cartoon Christmas Eve scene drawn with a tiny stdlib-only
raster canvas (2x supersampling, PNG encoded with zlib/struct).
Writes /output/entry.png (override with ENTRY_OUTPUT for local tests).
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor for anti-aliasing


def C(hexstr):
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


# palette
SKY_TOP = C("0a1c4e")
SKY_MID = C("173a7d")
SKY_LOW = C("2e6d9e")
SNOW = C("eef4ff")
SNOW_SH = C("c3d5f2")
SNOW_DEEP = C("9db8e4")
PINE = C("14532f")
PINE_DK = C("0c3a20")
PINE_LT = C("1f7a45")
BROWN = C("8a5a33")
BROWN_DK = C("5d3a1e")
BROWN_LT = C("b07c48")
CREAM = C("f3ddba")
MUZZLE = C("e8c491")
RED = C("d7263d")
RED_DK = C("9e1428")
GOLD = C("f6b93b")
GOLD_LT = C("ffd97a")
OUTLINE = C("2a1a2e")
WHITE = C("ffffff")
MOON = C("fff3c4")
TEAL = C("1b9aaa")
PURPLE = C("7b4ba8")
PINK = C("f28bb4")


class Canvas:
    def __init__(self, w, h, ss=SS):
        self.w, self.h, self.ss = w, h, ss
        self.W, self.H = w * ss, h * ss
        self.px = bytearray(self.W * self.H * 3)

    # -- low level ------------------------------------------------------
    def _span(self, y, x0, x1, col):
        if y < 0 or y >= self.H:
            return
        x0 = max(0, x0)
        x1 = min(self.W - 1, x1)
        if x1 < x0:
            return
        i = (y * self.W + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(col) * n

    def _blend_span(self, y, x0, x1, col, alpha):
        if y < 0 or y >= self.H:
            return
        x0 = max(0, x0)
        x1 = min(self.W - 1, x1)
        inv = 1.0 - alpha
        r, g, b = col
        base = y * self.W * 3
        for x in range(x0, x1 + 1):
            i = base + x * 3
            self.px[i] = int(self.px[i] * inv + r * alpha)
            self.px[i + 1] = int(self.px[i + 1] * inv + g * alpha)
            self.px[i + 2] = int(self.px[i + 2] * inv + b * alpha)

    # -- shapes (user coords, scaled internally) ------------------------
    def vgradient(self, stops):
        """stops: list of (y_fraction, color) covering 0..1 of height."""
        for yy in range(self.H):
            t = yy / max(1, self.H - 1)
            col = stops[-1][1]
            for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
                if t0 <= t <= t1:
                    f = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
                    col = tuple(int(c0[k] + (c1[k] - c0[k]) * f) for k in range(3))
                    break
            self._span(yy, 0, self.W - 1, col)

    def rect(self, x, y, w, h, col):
        s = self.ss
        for yy in range(int(y * s), int((y + h) * s)):
            self._span(yy, int(x * s), int((x + w) * s) - 1, col)

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0):
        s = self.ss
        cx, cy, rx, ry = cx * s, cy * s, rx * s, ry * s
        y0, y1 = int(cy - ry), int(cy + ry)
        for yy in range(y0, y1 + 1):
            dy = (yy - cy) / ry if ry else 0
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            if alpha >= 1.0:
                self._span(yy, int(cx - dx), int(cx + dx), col)
            else:
                self._blend_span(yy, int(cx - dx), int(cx + dx), col, alpha)

    def circle(self, cx, cy, r, col, alpha=1.0):
        self.ellipse(cx, cy, r, r, col, alpha)

    def polygon(self, pts, col, alpha=1.0):
        s = self.ss
        pts = [(x * s, y * s) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(pts)
        for yy in range(y0, y1 + 1):
            nodes = []
            for i in range(n):
                x1, y1e = pts[i]
                x2, y2e = pts[(i + 1) % n]
                if y1e == y2e:
                    continue
                if (y1e <= yy < y2e) or (y2e <= yy < y1e):
                    nodes.append(x1 + (yy - y1e) * (x2 - x1) / (y2e - y1e))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                if alpha >= 1.0:
                    self._span(yy, int(nodes[i]), int(nodes[i + 1]), col)
                else:
                    self._blend_span(yy, int(nodes[i]), int(nodes[i + 1]), col, alpha)

    def line(self, x1, y1, x2, y2, width, col, alpha=1.0):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist / max(1.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2, col, alpha)

    def polyline(self, pts, width, col, closed=False, alpha=1.0):
        seq = list(pts) + ([pts[0]] if closed else [])
        for (x1, y1), (x2, y2) in zip(seq, seq[1:]):
            self.line(x1, y1, x2, y2, width, col, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, col, alpha=1.0):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / max(1.0, width * 0.35)))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], width, col, alpha)
            prev = p

    def curve(self, p0, p1, p2, width, col, alpha=1.0):
        """Quadratic bezier as a thick stroke."""
        steps = 48
        prev = None
        for i in range(steps + 1):
            t = i / steps
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1]
            if prev:
                self.line(prev[0], prev[1], x, y, width, col, alpha)
            prev = (x, y)

    # -- output ----------------------------------------------------------
    def downsample(self):
        s = self.ss
        out = bytearray(self.w * self.h * 3)
        src = self.px
        SW = self.W
        for y in range(self.h):
            for x in range(self.w):
                r = g = b = 0
                for dy in range(s):
                    base = ((y * s + dy) * SW + x * s) * 3
                    for dx in range(s):
                        i = base + dx * 3
                        r += src[i]
                        g += src[i + 1]
                        b += src[i + 2]
                n = s * s
                o = (y * self.w + x) * 3
                out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
        return bytes(out)

    def save_png(self, path):
        raw = self.downsample()
        stride = self.w * 3
        scan = b"".join(b"\x00" + raw[y * stride:(y + 1) * stride]
                        for y in range(self.h))

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(scan, 9))
               + chunk(b"IEND", b""))
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "wb") as f:
            f.write(png)
        return len(png)


# ----------------------------------------------------------------------
# scene pieces
# ----------------------------------------------------------------------
def star(cv, x, y, r, col):
    cv.polygon([(x, y - r), (x + r * 0.28, y - r * 0.28), (x + r, y),
                (x + r * 0.28, y + r * 0.28), (x, y + r),
                (x - r * 0.28, y + r * 0.28), (x - r, y),
                (x - r * 0.28, y - r * 0.28)], col)


def pine(cv, x, base_y, h, col=PINE, dark=PINE_DK, ornaments=False):
    w = h * 0.42
    cv.rect(x - h * 0.035, base_y - h * 0.10, h * 0.07, h * 0.12, BROWN_DK)
    for i, (fy, fw) in enumerate([(0.0, 1.0), (0.30, 0.78), (0.58, 0.54)]):
        top = base_y - h * (0.34 + 0.33 * i + 0.33)
        bot = base_y - h * fy - h * 0.04
        half = w * fw / 2
        cv.polygon([(x, top), (x + half, bot), (x - half, bot)],
                   dark if i == 0 else col)
        # snow dusting on the tier edges
        cv.line(x - half, bot, x - half * 0.42, bot - (bot - top) * 0.30,
                max(3, h * 0.018), SNOW, alpha=0.5)
        cv.line(x + half, bot, x + half * 0.42, bot - (bot - top) * 0.30,
                max(3, h * 0.018), SNOW, alpha=0.5)
    if ornaments:
        for ox, oy, oc in [(-0.10, 0.22, RED), (0.09, 0.34, GOLD),
                           (-0.06, 0.52, TEAL), (0.05, 0.66, PINK),
                           (0.0, 0.80, GOLD)]:
            cv.circle(x + ox * h, base_y - oy * h, h * 0.028, oc)
        star(cv, x, base_y - h * 1.02, h * 0.07, GOLD_LT)


def gift(cv, x, y, w, h, box, ribbon):
    cv.rect(x - 4, y - 4, w + 8, h + 8, OUTLINE)
    cv.rect(x, y, w, h, box)
    cv.rect(x + w / 2 - w * 0.09, y, w * 0.18, h, ribbon)
    cv.rect(x, y + h * 0.30, w, h * 0.16, ribbon)
    cv.ellipse(x + w * 0.36, y - h * 0.10, w * 0.16, h * 0.13, ribbon)
    cv.ellipse(x + w * 0.64, y - h * 0.10, w * 0.16, h * 0.13, ribbon)
    cv.circle(x + w / 2, y - h * 0.06, w * 0.09, ribbon)


def sleigh(cv):
    # runners + struts
    cv.arc(845, 655, 150, 46, math.radians(8), math.radians(178), 13, GOLD)
    cv.arc(845, 655, 150, 46, math.radians(8), math.radians(178), 6, GOLD_LT)
    cv.arc(702, 648, 26, 26, math.radians(90), math.radians(330), 12, GOLD)
    cv.line(745, 640, 770, 585, 12, BROWN_DK)
    cv.line(925, 640, 905, 585, 12, BROWN_DK)
    cv.line(845, 668, 845, 600, 12, BROWN_DK)
    # body: swooping red hull with curled front (left) and high back (right)
    hull = [(700, 520), (712, 585), (760, 622), (880, 628), (945, 600),
            (968, 520), (975, 440), (940, 425), (920, 500), (880, 545),
            (770, 548), (725, 540)]
    cv.polygon([(x, y + 7) for x, y in hull], OUTLINE)
    cv.polygon(hull, RED)
    cv.polygon([(725, 545), (880, 545), (920, 505), (905, 560),
                (770, 585), (735, 575)], RED_DK)
    # gold trim + curl at the front
    cv.arc(712, 512, 34, 34, math.radians(90), math.radians(430), 13, GOLD)
    cv.circle(712, 512, 10, GOLD_LT)
    cv.polyline([(735, 560), (880, 562), (935, 520)], 9, GOLD)
    for bx in (790, 845, 900):
        cv.circle(bx, 585, 9, GOLD_LT)
    # gifts piled in the back
    gift(cv, 800, 448, 96, 84, TEAL, GOLD)
    gift(cv, 892, 428, 84, 96, PURPLE, PINK)
    gift(cv, 838, 372, 88, 80, RED, GOLD_LT)
    gift(cv, 748, 478, 70, 60, GOLD, RED)
    # Santa sack peeking behind gifts
    cv.ellipse(952, 470, 40, 58, C("b23a48"))
    cv.ellipse(952, 416, 22, 16, C("8e2a38"))
    # lantern hanging off a post at the sleigh's front
    cv.line(706, 520, 668, 452, 10, BROWN_DK)
    cv.circle(662, 505, 78, GOLD, alpha=0.10)
    cv.circle(662, 505, 46, GOLD_LT, alpha=0.16)
    cv.rect(640, 462, 44, 12, OUTLINE)
    cv.rect(636, 474, 52, 66, OUTLINE)
    cv.rect(643, 481, 38, 52, C("ffdf8a"))
    cv.ellipse(662, 507, 11, 17, C("fff6d8"))
    cv.rect(640, 540, 44, 10, OUTLINE)
    cv.line(662, 452, 662, 462, 6, OUTLINE)


def antler(cv, base, lean, scale=1.0, col=C("c99a63")):
    bx, by = base
    pts = [(bx, by),
           (bx + lean * 30 * scale, by - 80 * scale),
           (bx + lean * 66 * scale, by - 150 * scale),
           (bx + lean * 92 * scale, by - 205 * scale)]
    cv.polyline(pts, 22 * scale, OUTLINE)
    cv.polyline(pts, 14 * scale, col)
    tines = [((bx + lean * 22 * scale, by - 62 * scale),
              (bx - lean * 26 * scale, by - 118 * scale)),
             ((bx + lean * 52 * scale, by - 128 * scale),
              (bx + lean * 8 * scale, by - 196 * scale)),
             ((bx + lean * 80 * scale, by - 182 * scale),
              (bx + lean * 128 * scale, by - 232 * scale))]
    for a, b in tines:
        cv.line(a[0], a[1], b[0], b[1], 17 * scale, OUTLINE)
        cv.line(a[0], a[1], b[0], b[1], 10 * scale, col)


def reindeer(cv):
    # soft shadow in the snow
    cv.ellipse(470, 812, 330, 52, SNOW_DEEP, alpha=0.75)
    cv.ellipse(470, 806, 270, 40, SNOW_SH, alpha=0.8)

    # far-side folded legs (darker)
    cv.line(560, 768, 700, 786, 54, BROWN_DK)
    cv.ellipse(716, 788, 34, 24, OUTLINE)
    cv.line(330, 772, 205, 790, 50, BROWN_DK)

    # tail
    cv.ellipse(716, 600, 42, 58, OUTLINE)
    cv.ellipse(712, 598, 34, 50, CREAM)

    # body: big resting loaf
    cv.ellipse(480, 662, 268, 152, OUTLINE)
    cv.ellipse(480, 656, 258, 143, BROWN)
    cv.ellipse(545, 610, 190, 96, BROWN_LT, alpha=0.55)   # back highlight
    cv.ellipse(478, 726, 205, 78, CREAM)                   # belly
    cv.ellipse(478, 716, 190, 66, C("f8e8cc"))
    # snow dusting along the back — he's been out a while
    for sx, sy, sr in [(360, 540, 46), (470, 522, 58), (585, 538, 48), (665, 572, 34)]:
        cv.ellipse(sx, sy, sr, sr * 0.34, WHITE, alpha=0.92)

    # near hind leg folded, hoof tucked
    cv.ellipse(618, 742, 104, 62, OUTLINE)
    cv.ellipse(618, 738, 96, 55, BROWN)
    cv.line(640, 782, 548, 796, 46, BROWN)
    cv.ellipse(532, 798, 36, 25, OUTLINE)
    cv.ellipse(530, 796, 30, 20, C("3a2a3a"))

    # front legs stretched forward as a pillow for the head
    cv.line(360, 748, 205, 772, 62, OUTLINE)
    cv.line(360, 744, 208, 766, 50, BROWN)
    cv.line(350, 788, 190, 806, 58, OUTLINE)
    cv.line(350, 784, 194, 800, 46, BROWN_LT)
    cv.ellipse(178, 806, 38, 26, OUTLINE)   # hoof, still in the harness loop
    cv.ellipse(176, 804, 32, 21, C("3a2a3a"))
    cv.arc(196, 792, 40, 30, math.radians(-30), math.radians(210), 13, RED)
    cv.arc(196, 792, 40, 30, math.radians(-30), math.radians(210), 6, RED_DK)

    # neck + head resting low, facing left
    cv.polygon([(330, 560), (420, 600), (400, 740), (300, 730), (262, 640)], BROWN)
    cv.ellipse(268, 632, 138, 108, OUTLINE)
    cv.ellipse(268, 626, 129, 100, BROWN)
    cv.ellipse(300, 578, 92, 58, BROWN_LT, alpha=0.6)
    # muzzle
    cv.ellipse(168, 672, 84, 62, OUTLINE)
    cv.ellipse(168, 668, 77, 56, MUZZLE)
    cv.ellipse(190, 700, 52, 30, CREAM)
    # the famous nose, dimmed to a sleepy glow
    cv.circle(104, 648, 52, RED, alpha=0.20)
    cv.circle(104, 648, 34, OUTLINE)
    cv.circle(104, 648, 29, RED)
    cv.ellipse(93, 636, 11, 8, WHITE, alpha=0.9)
    # sleepy smile + cheek
    cv.arc(196, 690, 34, 22, math.radians(15), math.radians(120), 7, BROWN_DK)
    cv.ellipse(238, 682, 30, 19, PINK, alpha=0.55)
    # closed eye: a happy downward arc with lashes
    cv.arc(262, 618, 30, 24, math.radians(25), math.radians(155), 9, OUTLINE)
    for lx, ly, dx, dy in [(238, 630, -10, 12), (262, 638, 0, 14), (286, 630, 10, 12)]:
        cv.line(lx, ly, lx + dx, ly + dy, 6, OUTLINE)
    # ear flopped sideways
    cv.polygon([(352, 566), (438, 540), (446, 578), (372, 612)], OUTLINE)
    cv.polygon([(356, 570), (428, 550), (432, 574), (374, 602)], BROWN)
    cv.polygon([(368, 578), (414, 564), (416, 578), (380, 594)], PINK)

    # antlers (one with a tiny bauble + snow)
    antler(cv, (300, 540), lean=1, scale=1.0)
    antler(cv, (238, 548), lean=-1, scale=0.88)
    cv.circle(404, 352, 13, TEAL)
    cv.circle(400, 348, 4, WHITE)
    cv.ellipse(330, 408, 30, 11, WHITE, alpha=0.9)

    # Santa hat slipped down over the forehead, flopping sideways
    cv.polygon([(196, 566), (238, 452), (330, 408), (438, 452),
                (462, 512), (392, 512), (330, 478), (262, 540)], OUTLINE)
    cv.polygon([(204, 560), (244, 462), (330, 420), (428, 458),
                (450, 506), (390, 500), (328, 468), (264, 532)], RED)
    cv.polygon([(244, 462), (330, 420), (380, 442), (300, 500), (264, 532)],
               C("e84a5f"), alpha=0.7)
    cv.circle(458, 522, 30, OUTLINE)
    cv.circle(458, 520, 25, WHITE)          # pom-pom
    cv.line(196, 578, 352, 528, 44, OUTLINE)  # brim, slid low
    cv.line(198, 574, 350, 525, 34, WHITE)
    for bx, by in [(232, 566), (282, 550), (328, 534)]:
        cv.circle(bx, by, 15, WHITE)

    # harness: collar with bells, girth strap, sagging traces to sleigh
    # (the slack traces themselves are drawn after the girth strap below,
    #  on top of the body, so the reindeer-to-sleigh link actually reads)
    cv.polygon([(372, 548), (424, 572), (404, 736), (352, 716)], OUTLINE)
    cv.polygon([(378, 556), (416, 576), (398, 726), (360, 708)], RED)
    for bx, by in [(392, 612), (388, 662), (384, 706)]:
        cv.circle(bx, by, 17, OUTLINE)
        cv.circle(bx, by, 14, GOLD)
        cv.circle(bx - 4, by - 5, 4, GOLD_LT)
    cv.polygon([(540, 528), (584, 532), (590, 760), (546, 768)], OUTLINE)
    cv.polygon([(547, 536), (577, 539), (583, 752), (553, 758)], RED_DK)
    cv.circle(565, 640, 16, GOLD)
    cv.circle(560, 635, 5, GOLD_LT)
    # slack traces draped over the rump to the sleigh's front curl:
    # thick red straps with a dark outline so they read against the
    # brown body, sagging because nobody is pulling anything tonight
    for p0, p1, p2 in [((565, 548), (658, 598), (738, 540)),
                       ((572, 648), (672, 708), (744, 598))]:
        cv.curve(p0, p1, p2, 23, OUTLINE)
        cv.curve(p0, p1, p2, 15, RED)
        cv.curve(p0, p1, p2, 6, C("e84a5f"))
    # gold connector rings where the traces meet girth and sleigh
    for rx, ry in [(565, 548), (738, 540), (572, 648), (744, 598)]:
        cv.circle(rx, ry, 15, OUTLINE)
        cv.circle(rx, ry, 11, GOLD)
        cv.circle(rx, ry, 5, RED_DK)
    # one strap unbuckled, dangling in the snow with its buckle
    cv.curve((575, 745), (610, 820), (668, 838), 20, OUTLINE)
    cv.curve((575, 745), (610, 820), (668, 838), 13, RED)
    cv.rect(656, 820, 52, 40, OUTLINE)
    cv.rect(663, 827, 38, 26, GOLD)
    cv.rect(674, 833, 16, 14, SNOW)
    cv.line(708, 840, 748, 852, 12, RED)


def aurora(cv):
    """Northern-lights ribbons sweeping the upper-right sky: translucent
    sine bands (teal core, green and violet fringes) with faint curtain
    streaks, so the dark empty sky gains Christmas magic and depth
    without competing with the moon or the Z's."""
    bands = [
        # (base_y, amplitude, thickness, color, alpha, phase)
        (150, 46, 92, C("2ee6a8"), 0.15, 0.0),
        (196, 52, 66, C("7cffb2"), 0.12, 0.9),
        (112, 40, 58, C("9b6bff"), 0.11, 1.7),
    ]
    for base_y, amp, thick, col, alpha, phase in bands:
        top, bot = [], []
        for i in range(41):
            x = 290 + (W - 290) * i / 40
            # fade the ribbon in from the left so it never hits the moon
            y = base_y + amp * math.sin(i / 40 * math.pi * 1.6 + phase)
            taper = min(1.0, i / 7) * (0.55 + 0.45 * math.sin(i / 40 * math.pi))
            top.append((x, y - thick * taper / 2))
            bot.append((x, y + thick * taper / 2))
        cv.polygon(top + bot[::-1], col, alpha=alpha)
        # bright core line along the ribbon's spine
        spine = [(290 + (W - 290) * i / 40,
                  base_y + amp * math.sin(i / 40 * math.pi * 1.6 + phase))
                 for i in range(41)]
        cv.polyline(spine, 5, col, alpha=alpha + 0.09)
    # faint vertical curtain streaks hanging from the main band
    for i in range(26):
        x = 430 + i * 23
        y = 150 + 46 * math.sin((x - 290) / (W - 290) * math.pi * 1.6)
        cv.line(x, y + 8, x - 14, y + 86 + 26 * math.sin(i * 1.3),
                9, C("2ee6a8"), alpha=0.055)


def draw():
    cv = Canvas(W, H)
    cv.vgradient([(0.0, SKY_TOP), (0.45, SKY_MID), (0.72, SKY_LOW), (1.0, SKY_LOW)])
    aurora(cv)

    # stars (deterministic scatter)
    seed = 1234567
    def rnd():
        nonlocal seed
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        return seed / 2 ** 31
    for _ in range(150):
        x, y = rnd() * W, rnd() * 560
        r = 1.6 + rnd() * 2.6
        cv.circle(x, y, r, WHITE, alpha=0.45 + rnd() * 0.55)
    for sx, sy in [(150, 120), (470, 80), (700, 170), (905, 90), (330, 230)]:
        star(cv, sx, sy, 15, C("fff6d8"))

    # moon, top-left, with a sleepy face echoing the gag
    cv.circle(140, 148, 118, MOON, alpha=0.18)
    cv.circle(140, 148, 88, MOON)
    cv.circle(112, 118, 16, C("f0dfa8"))
    cv.circle(168, 178, 12, C("f0dfa8"))
    cv.circle(178, 112, 9, C("f0dfa8"))
    cv.arc(112, 150, 15, 11, math.radians(20), math.radians(160), 6, C("c9a86a"))
    cv.arc(164, 150, 15, 11, math.radians(20), math.radians(160), 6, C("c9a86a"))
    cv.arc(138, 178, 14, 10, math.radians(30), math.radians(150), 6, C("c9a86a"))
    cv.ellipse(96, 172, 13, 8, PINK, alpha=0.5)
    cv.ellipse(182, 172, 13, 8, PINK, alpha=0.5)

    # distant snowy hills
    cv.ellipse(180, 760, 460, 190, C("7fa6d9"))
    cv.ellipse(880, 780, 480, 210, C("6f97cf"))
    cv.ellipse(520, 820, 620, 200, C("8fb2e0"))

    # pine forest backdrop
    pine(cv, 66, 700, 330)
    pine(cv, 150, 716, 250)
    pine(cv, 952, 712, 360, ornaments=True)
    pine(cv, 862, 700, 240)
    pine(cv, 560, 688, 190)
    pine(cv, 452, 682, 150)

    # snow field
    cv.polygon([(0, 700), (220, 668), (520, 690), (800, 664),
                (1024, 692), (1024, 1024), (0, 1024)], SNOW)
    cv.ellipse(300, 920, 420, 110, C("f7faff"))
    cv.ellipse(820, 950, 380, 100, SNOW_SH, alpha=0.55)
    # sleigh tracks curving in from the right
    cv.curve((1024, 760), (920, 730), (800, 712), 7, SNOW_DEEP, alpha=0.8)
    cv.curve((1024, 806), (915, 778), (795, 752), 7, SNOW_DEEP, alpha=0.8)
    # little hoofprints trailing off to the left — he walked, then gave up
    for i, (fx, fy) in enumerate([(70, 902), (128, 884), (84, 852),
                                  (150, 838), (196, 858), (140, 800)]):
        cv.ellipse(fx, fy, 17, 11, SNOW_DEEP, alpha=0.85)
        cv.ellipse(fx + 26, fy + 16, 17, 11, SNOW_DEEP, alpha=0.7)

    sleigh(cv)
    reindeer(cv)

    # snore bubbles + floating Z shapes above the nose
    for bx, by, br in [(92, 560, 14), (74, 514, 20), (102, 462, 27)]:
        cv.circle(bx, by, br, WHITE, alpha=0.35)
        cv.arc(bx, by, br, br, math.radians(120), math.radians(300), 5,
               WHITE, alpha=0.8)
    for zx, zy, zs, za in [(150, 430, 30, 0.85), (205, 368, 44, 0.95),
                           (252, 272, 60, 1.0)]:
        pts = [(zx, zy), (zx + zs, zy), (zx, zy + zs * 0.92),
               (zx + zs, zy + zs * 0.92)]
        cv.polyline(pts, zs * 0.30, C("bfe0ff"), alpha=za)
        cv.polyline(pts, zs * 0.17, WHITE, alpha=za)

    # a dropped gift + candy cane in the snow (the shift isn't finished)
    gift(cv, 836, 852, 86, 72, C("2e8b57"), GOLD_LT)
    cv.line(952, 958, 952, 884, 27, OUTLINE)
    cv.arc(978, 884, 26, 26, math.radians(180), math.radians(360), 27, OUTLINE)
    cv.line(952, 958, 952, 884, 19, WHITE)
    cv.arc(978, 884, 26, 26, math.radians(180), math.radians(360), 19, WHITE)
    for cy in (902, 928, 954):
        cv.line(942, cy, 962, cy - 13, 11, RED)
    cv.arc(978, 884, 26, 26, math.radians(215), math.radians(255), 11, RED)
    cv.arc(978, 884, 26, 26, math.radians(300), math.radians(340), 11, RED)
    cv.ellipse(958, 966, 48, 13, SNOW_SH, alpha=0.8)

    # falling snow, foreground
    seed = 987654
    for _ in range(190):
        x, y = rnd() * W, rnd() * H
        r = 2.0 + rnd() * 4.5
        cv.circle(x, y, r, WHITE, alpha=0.35 + rnd() * 0.6)
    for sx, sy in [(90, 330), (640, 120), (960, 300), (520, 420), (760, 880)]:
        star(cv, sx, sy, 13, WHITE)

    return cv


def main():
    out = os.environ.get("ENTRY_OUTPUT", "/output/entry.png")
    cv = draw()
    size = cv.save_png(out)
    print(f"wrote {out} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
