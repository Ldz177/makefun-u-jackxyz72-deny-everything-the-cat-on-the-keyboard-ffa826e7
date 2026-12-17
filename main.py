#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

A single-frame children's-book style gag drawn with nothing but the
Python standard library: a tiny scanline rasteriser (supersampled 2x
for smooth edges) plus a hand-rolled PNG encoder (zlib + struct).

The joke, readable at thumbnail size: a huge innocent orange cat sits
on a keyboard, one paw raised in a "not me!" wave, the other paw
still squashing a glowing ENTER key -- while the monitor behind it
shows a screenful of gibberish already marked SENT!, with 47 replies.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)

# ---------------------------------------------------------------- palette
NAVY_TOP = (16, 24, 48)
NAVY_BOT = (30, 43, 78)
GLOW = (42, 58, 99)
INK = (24, 20, 38)          # outlines
ORANGE = (245, 146, 44)
ORANGE_D = (214, 104, 24)
ORANGE_L = (255, 178, 92)
CREAM = (255, 238, 205)
PINK = (244, 130, 152)
PINK_D = (222, 84, 112)
BLUSH = (250, 160, 110)
SCREEN = (196, 243, 255)
SCREEN_D = (140, 214, 240)
RED = (232, 48, 64)
GREEN = (46, 204, 113)
GREEN_L = (140, 255, 180)
KEY = (72, 86, 120)
KEY_L = (104, 120, 158)
KEY_D = (44, 54, 82)
WHITE = (255, 255, 255)
YELLOW = (255, 209, 64)
BLUE_DROP = (96, 196, 255)


# ---------------------------------------------------------------- raster
def _row(y, x0, x1, col):
    if y < 0 or y >= SH:
        return
    x0 = max(0, int(x0))
    x1 = min(SW, int(x1))
    if x1 <= x0:
        return
    i = (y * SW + x0) * 3
    buf[i:i + (x1 - x0) * 3] = bytes(col) * (x1 - x0)


def rect(x0, y0, x1, y1, col):
    for y in range(int(y0 * SS), int(y1 * SS)):
        _row(y, x0 * SS, x1 * SS, col)


def ellipse(cx, cy, rx, ry, col):
    y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
    for y in range(y0, y1 + 1):
        t = ((y / SS) - cy) / ry
        if abs(t) >= 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _row(y, (cx - dx) * SS, (cx + dx) * SS, col)


def circle(cx, cy, r, col):
    ellipse(cx, cy, r, r, col)


def poly(pts, col):
    """Scanline even-odd polygon fill (pts in image coords)."""
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys) * SS), int(max(ys) * SS)
    n = len(pts)
    edges = [(pts[i], pts[(i + 1) % n]) for i in range(n)]
    for y in range(y0, y1 + 1):
        fy = y / SS
        xs = []
        for (ax, ay), (bx, by) in edges:
            if (ay <= fy < by) or (by <= fy < ay):
                xs.append(ax + (fy - ay) * (bx - ax) / (by - ay))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _row(y, xs[i] * SS, xs[i + 1] * SS, col)


def rrect(x0, y0, x1, y1, r, col):
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
    for y in range(int(y0 * SS), int(y1 * SS) + 1):
        fy = y / SS
        inset = 0.0
        if fy < y0 + r:
            d = (y0 + r) - fy
            inset = r - math.sqrt(max(0.0, r * r - d * d))
        elif fy > y1 - r:
            d = fy - (y1 - r)
            inset = r - math.sqrt(max(0.0, r * r - d * d))
        _row(y, (x0 + inset) * SS, (x1 - inset) * SS, col)


def capsule(x0, y0, x1, y1, r, col):
    """Thick line with round caps, as an approximated polygon."""
    ang = math.atan2(y1 - y0, x1 - x0)
    pts = []
    for i in range(9):                      # cap around (x1, y1)
        a = ang - math.pi / 2 + i * math.pi / 8
        pts.append((x1 + r * math.cos(a), y1 + r * math.sin(a)))
    for i in range(9):                      # cap around (x0, y0)
        a = ang + math.pi / 2 + i * math.pi / 8
        pts.append((x0 + r * math.cos(a), y0 + r * math.sin(a)))
    poly(pts, col)


def arc(cx, cy, rx, ry, a0, a1, width, col):
    """Thick elliptical arc (angles in degrees, 0 = +x, clockwise)."""
    steps = max(8, int(abs(a1 - a0) / 6))
    outer, inner = [], []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        outer.append((cx + (rx + width / 2) * math.cos(a),
                      cy + (ry + width / 2) * math.sin(a)))
        inner.append((cx + (rx - width / 2) * math.cos(a),
                      cy + (ry - width / 2) * math.sin(a)))
    poly(outer + inner[::-1], col)


def ring(cx, cy, rx, ry, width, col):
    arc(cx, cy, rx, ry, 0, 360, width, col)


def outlined_ellipse(cx, cy, rx, ry, fill, line=7, line_col=INK):
    ellipse(cx, cy, rx + line, ry + line, line_col)
    ellipse(cx, cy, rx, ry, fill)


def outlined_rrect(x0, y0, x1, y1, r, fill, line=7, line_col=INK):
    rrect(x0 - line, y0 - line, x1 + line, y1 + line, r + line, line_col)
    rrect(x0, y0, x1, y1, r, fill)


def outlined_poly(pts, fill, line=7, line_col=INK):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    big = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy) or 1
        big.append((x + dx / d * line, y + dy / d * line))
    poly(big, line_col)
    poly(pts, fill)


# ---------------------------------------------------------------- stroke font
# Glyphs on a 4x6 grid, polylines separated by ';', points "x,y".
GLYPHS = {
    'A': "0,6 2,0 4,6;1,4 3,4",
    'B': "0,0 0,6;0,0 2.6,0 3.4,1.5 2.6,3 0,3;2.6,3 3.6,4.5 2.6,6 0,6",
    'C': "3.8,1.2 2,0 0.4,1.6 0.4,4.4 2,6 3.8,4.8",
    'D': "0,0 0,6;0,0 2.2,0 4,2 4,4 2.2,6 0,6",
    'E': "4,0 0,0 0,6 4,6;0,3 3,3",
    'F': "4,0 0,0 0,6;0,3 3,3",
    'G': "3.8,1.2 2,0 0.4,1.6 0.4,4.4 2,6 4,4.6 4,3.4 2.4,3.4",
    'H': "0,0 0,6;4,0 4,6;0,3 4,3",
    'I': "2,0 2,6;0.6,0 3.4,0;0.6,6 3.4,6",
    'J': "4,0 4,4.6 2.6,6 0.8,5.4 0.4,4",
    'K': "0,0 0,6;4,0 0.4,3.2;1.4,2.4 4,6",
    'L': "0,0 0,6 4,6",
    'M': "0,6 0,0 2,3 4,0 4,6",
    'N': "0,6 0,0 4,6 4,0",
    'O': "2,0 3.8,1.2 3.8,4.8 2,6 0.2,4.8 0.2,1.2 2,0",
    'P': "0,6 0,0 2.8,0 4,1.5 2.8,3 0,3",
    'Q': "2,0 3.8,1.2 3.8,4.8 2,6 0.2,4.8 0.2,1.2 2,0;2.6,4.2 4.2,6.2",
    'R': "0,6 0,0 2.8,0 4,1.5 2.8,3 0,3;2.2,3 4,6",
    'S': "3.6,1.2 2.4,0.2 1,0.6 0.5,1.8 1.2,2.8 2.8,3.4 3.5,4.4 2.8,5.6 1.2,5.8 0.4,4.9",
    'T': "0,0 4,0;2,0 2,6",
    'U': "0,0 0,4.6 2,6 4,4.6 4,0",
    'V': "0,0 2,6 4,0",
    'W': "0,0 1,6 2,2.4 3,6 4,0",
    'X': "0,0 4,6;4,0 0,6",
    'Y': "0,0 2,2.8 4,0;2,2.8 2,6",
    'Z': "0,0 4,0 0,6 4,6",
    '0': "2,0 3.6,1.2 3.6,4.8 2,6 0.4,4.8 0.4,1.2 2,0",
    '1': "1,1.4 2.4,0 2.4,6;0.8,6 3.6,6",
    '2': "0.4,1.4 2,0 3.6,1.4 0.4,6 3.8,6",
    '3': "0.4,1 2.2,0 3.6,1.6 2.2,3 3.6,4.4 2.2,6 0.4,5",
    '4': "2.8,6 2.8,0 0,4.2 4,4.2",
    '5': "3.8,0 0.6,0 0.6,2.6 2.4,2.4 3.8,3.8 2.4,6 0.4,5.2",
    '6': "3.6,1.2 1.6,0.4 0.4,3 0.4,4.8 2,6 3.6,4.8 3.6,3.4 2,2.6 0.4,3.4",
    '7': "0.2,0 4,0 1.8,6",
    '8': "2,3 0.6,1.6 2,0 3.4,1.6 2,3 0.4,4.6 2,6 3.6,4.6 2,3",
    '9': "0.4,4.8 2.4,5.6 3.6,3 3.6,1.2 2,0 0.4,1.2 0.4,2.6 2,3.4 3.6,2.6",
    'a': "3.4,2.4 2,2 0.4,3 0.4,5 2,6 3.4,5.2;3.4,2 3.4,6",
    'b': "0.6,0 0.6,6;0.6,3.4 2,2.2 3.4,3 3.4,5 2,6 0.6,5.4",
    'c': "3.6,3 2,2 0.4,3.2 0.4,5 2,6 3.6,5.2",
    'd': "3.4,0 3.4,6;3.4,3.4 2,2.2 0.6,3 0.6,5 2,6 3.4,5.4",
    'e': "0.4,4 3.6,4 3.4,2.6 2,2 0.4,3.2 0.6,5.2 2,6 3.6,5.2",
    'f': "3.4,0.6 2.2,0 1.4,1.2 1.4,6;0.4,2.6 2.6,2.6",
    'g': "3.4,2.2 2,2 0.4,3 0.4,5 2,6 3.4,5.2;3.4,2 3.4,5.4 2,6.6 0.4,6",
    'h': "0.6,0 0.6,6;0.6,3.6 2,2.2 3.4,3 3.4,6",
    'i': "2,2.2 2,6;2,0.6 2,0.7",
    'j': "2.8,2.2 2.8,5.4 1.6,6.6 0.4,6;2.8,0.6 2.8,0.7",
    'k': "0.6,0 0.6,6;3.4,2.2 0.8,4.2;1.6,3.6 3.6,6",
    'l': "2,0 2,6",
    'm': "0.4,6 0.4,2.2;0.4,3.6 1.6,2.2 2.2,3.4 2.2,6;2.2,3.6 3.2,2.2 3.8,3.2 3.8,6",
    'n': "0.6,6 0.6,2.2;0.6,3.6 2,2.2 3.4,3 3.4,6",
    'o': "2,2 3.6,3 3.6,5 2,6 0.4,5 0.4,3 2,2",
    'p': "0.6,6.6 0.6,2.2;0.6,3 2,2.2 3.4,3 3.4,5 2,6 0.6,5.4",
    'q': "3.4,6.6 3.4,2.2;3.4,3 2,2.2 0.6,3 0.6,5 2,6 3.4,5.4",
    'r': "0.6,6 0.6,2.2;0.6,3.8 2,2.2 3.4,2.4",
    's': "3.6,2.8 2,2 0.6,3 2,4.2 3.4,5 2,6 0.4,5.4",
    't': "2,0.8 2,5.2 3.2,6;0.6,2.6 3.4,2.6",
    'u': "0.6,2.2 0.6,5 2,6 3.4,5.2;3.4,2.2 3.4,6",
    'v': "0.4,2.2 2,6 3.6,2.2",
    'w': "0.2,2.2 1,6 2,3.2 3,6 3.8,2.2",
    'x': "0.4,2.2 3.6,6;3.6,2.2 0.4,6",
    'y': "0.4,2.2 2,4.8 3.6,2.2;2,4.8 1.2,6.6",
    'z': "0.4,2.2 3.6,2.2 0.4,6 3.6,6",
    ';': "2,2.6 2,2.7;2.4,4.4 1.8,6",
    ',': "2.4,4.6 1.8,6.2",
    '.': "2,5.8 2,5.9",
    '!': "2,0 2,4.2;2,5.6 2,5.7",
    '?': "0.6,1.4 2,0 3.6,1.4 2,3.2 2,4.2;2,5.6 2,5.7",
    "'": "2,0 1.8,1.4",
    '-': "0.6,3 3.4,3",
    ' ': "",
}


def text_width(s, size):
    return len(s) * size * 0.74


def draw_text(s, x, y, size, col, weight=None, align="left"):
    """Stroke text; (x, y) is top-left unless align='center' (x = centre)."""
    w = weight or max(3.0, size * 0.16)
    total = text_width(s, size)
    if align == "center":
        x -= total / 2
    scale = size / 6.0
    cx = x
    for ch in s:
        glyph = GLYPHS.get(ch, "")
        for line in glyph.split(';'):
            pts = []
            for tok in line.split():
                gx, gy = tok.split(',')
                pts.append((cx + float(gx) * scale, y + float(gy) * scale))
            for i in range(len(pts) - 1):
                capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                        w / 2, col)
            if len(pts) == 1:
                circle(pts[0][0], pts[0][1], w / 2, col)
        cx += size * 0.74
    return total


# ---------------------------------------------------------------- scene
def background():
    for y in range(SH):
        t = y / SH
        col = tuple(int(NAVY_TOP[i] + (NAVY_BOT[i] - NAVY_TOP[i]) * t)
                    for i in range(3))
        _row(y, 0, SW, col)
    # soft halo behind the cat + a few wall dots
    circle(380, 460, 400, GLOW)
    circle(380, 460, 320, (52, 70, 112))
    for (x, y, r) in [(90, 210, 7), (150, 700, 6), (950, 580, 7),
                      (60, 560, 5), (905, 150, 5), (520, 90, 6)]:
        circle(x, y, r, (90, 112, 160))


def monitor():
    # glow, frame, screen
    outlined_rrect(588, 62, 992, 478, 30, (13, 17, 32), line=8)
    rrect(612, 88, 968, 424, 18, SCREEN)
    rrect(612, 88, 968, 424, 18, SCREEN)  # flat; shading strip below
    rect(612, 380, 968, 424, SCREEN_D)
    # window dots
    for i, c in enumerate([RED, YELLOW, GREEN]):
        circle(640 + i * 34, 112, 10, c)
    # the gibberish that already went out
    draw_text("asdfjkl;", 652, 140, 50, INK, weight=10)
    draw_text("qwertyui", 652, 208, 50, INK, weight=10)
    draw_text("zxcvbnm,", 652, 276, 50, (70, 84, 120), weight=10)
    # SENT! banner across the bottom of the screen
    rrect(612, 356, 968, 424, 14, RED)
    draw_text("SENT!", 806, 364, 50, WHITE, weight=11, align="center")
    # stand
    poly([(740, 478), (840, 478), (868, 540), (712, 540)], (13, 17, 32))
    rrect(676, 532, 904, 556, 10, (13, 17, 32))


def cat_body_and_head():
    # body + belly
    outlined_ellipse(372, 730, 302, 252, ORANGE, line=8)
    ellipse(372, 792, 196, 168, CREAM)
    # ears (right ear flopped over, guilty-style)
    outlined_poly([(118, 318), (150, 92), (330, 196)], ORANGE, line=8)
    outlined_poly([(160, 286), (182, 150), (282, 212)], PINK, line=5)
    outlined_poly([(452, 178), (636, 118), (648, 330), (540, 262)],
                  ORANGE, line=8)
    outlined_poly([(500, 200), (600, 162), (606, 292), (548, 248)],
                  PINK, line=5)
    # head
    outlined_ellipse(372, 428, 296, 262, ORANGE, line=8)
    # forehead + cheek stripes
    for dx in (-92, 0, 92):
        capsule(372 + dx, 196, 372 + dx * 0.82, 262, 13, ORANGE_D)
    for sx in (-1, 1):
        capsule(372 + sx * 262, 452, 372 + sx * 196, 470, 11, ORANGE_D)
        capsule(372 + sx * 258, 522, 372 + sx * 198, 528, 11, ORANGE_D)
    # muzzle
    ellipse(372, 556, 158, 100, CREAM)
    # blush
    ellipse(168, 540, 52, 30, BLUSH)
    ellipse(576, 540, 52, 30, BLUSH)
    # huge innocent eyes, straight at the viewer
    for ex in (258, 486):
        outlined_ellipse(ex, 424, 74, 92, WHITE, line=7)
        ellipse(ex, 436, 36, 50, INK)
        circle(ex - 14, 414, 13, WHITE)
        circle(ex + 12, 458, 7, WHITE)
    # brows shot up in protest
    arc(258, 330, 74, 40, 195, 345, 15, INK)
    arc(486, 330, 74, 40, 195, 345, 15, INK)
    # nose + tiny caught-in-the-act "o" mouth
    outlined_poly([(340, 522), (404, 522), (372, 556)], PINK_D, line=5)
    outlined_ellipse(372, 600, 21, 27, (120, 40, 52), line=6)
    # whiskers
    for sx in (-1, 1):
        for dy, tilt in ((-16, -26), (8, 0), (32, 26)):
            capsule(372 + sx * 120, 548 + dy, 372 + sx * 232,
                    548 + dy + tilt, 5, (255, 244, 220))


def keyboard():
    # base, in slight perspective
    outlined_poly([(36, 776), (988, 724), (1040, 1030), (-16, 1030)],
                  KEY_D, line=8)
    rows = [  # (y_top, y_bot, x_left, x_right, n_keys)
        (756, 812, 70, 962, 9),
        (824, 892, 52, 986, 9),
    ]
    letters = ["qwertyuio", "asdfghjkl"]
    for ri, (yt, yb, xl, xr, n) in enumerate(rows):
        kw = (xr - xl) / n
        for i in range(n):
            x0 = xl + i * kw + 5
            x1 = xl + (i + 1) * kw - 5
            pressed = (ri == 1 and i in (1, 2, 3))  # under the cat's butt
            col = YELLOW if pressed else KEY_L
            dy = 7 if pressed else 0
            outlined_rrect(x0, yt + dy, x1, yb + dy, 12, col, line=5)
            if i < len(letters[ri]):
                draw_text(letters[ri][i], (x0 + x1) / 2, yt + 12 + dy, 40,
                          INK if pressed else (220, 230, 250),
                          weight=8, align="center")
    # spacebar, squashed flat by the cat
    outlined_rrect(56, 906, 566, 994, 18, KEY_L, line=6)
    draw_text("asdf asdf", 311, 928, 44, (70, 84, 116), weight=9,
              align="center")
    # the glowing ENTER key, mid-press
    for grow, col in [(26, (30, 110, 70)), (14, (36, 160, 92))]:
        rrect(618 - grow, 852 - grow, 988 + grow, 1000 + grow, 30, col)
    outlined_rrect(618, 866, 988, 1000, 24, GREEN, line=8)
    draw_text("ENTER", 690, 920, 40, WHITE, weight=11, align="center")
    # impact starburst around the press point
    for ang in range(0, 360, 36):
        a = math.radians(ang)
        capsule(876 + 104 * math.cos(a), 926 + 70 * math.sin(a),
                876 + 136 * math.cos(a), 926 + 92 * math.sin(a), 7, YELLOW)


def arms_and_tail():
    # tail curling round the front-left of the keyboard, stripes and all
    arc(292, 952, 258, 92, 150, 352, 68, INK)
    arc(292, 952, 258, 92, 150, 352, 54, ORANGE)
    for ang in (180, 222, 264, 306):
        a = math.radians(ang)
        capsule(292 + 232 * math.cos(a), 952 + 66 * math.sin(a),
                292 + 284 * math.cos(a), 952 + 118 * math.sin(a),
                12, ORANGE_D)
    outlined_ellipse(548, 940, 38, 30, ORANGE_L, line=6)  # tail tip
    # raised paw: "not me!" wave, pads to the viewer
    capsule(168, 688, 104, 478, 64, INK)
    capsule(168, 688, 104, 478, 55, ORANGE)
    arc(52, 392, 78, 104, 120, 235, 10, WHITE)      # wave motion arcs
    arc(52, 392, 112, 140, 128, 228, 10, (160, 190, 230))
    outlined_ellipse(104, 404, 76, 92, ORANGE_L, line=8)
    ellipse(104, 436, 36, 30, PINK)                  # main pad
    for dx, dy in [(-44, -38), (-15, -56), (15, -56), (44, -38)]:
        ellipse(104 + dx, 404 + dy, 15, 19, PINK)    # toe beans
    # the other paw: still squashing ENTER
    capsule(548, 668, 848, 896, 66, INK)
    capsule(548, 668, 848, 896, 57, ORANGE)
    for t in (0.35, 0.55, 0.75):                     # arm stripes
        x = 548 + (848 - 548) * t
        y = 668 + (896 - 668) * t
        capsule(x - 34, y + 30, x + 30, y - 36, 11, ORANGE_D)
    outlined_ellipse(876, 926, 94, 60, ORANGE_L, line=8)
    for dx in (-56, -19, 19, 56):                    # toe separations
        capsule(876 + dx, 900, 876 + dx * 1.15, 936, 6, ORANGE_D)


def extras():
    # speech bubble: the denial itself
    poly([(196, 128), (268, 128), (252, 196)], WHITE)
    outlined_rrect(16, 24, 374, 140, 52, WHITE, line=8)
    draw_text("NOT ME!", 195, 54, 58, RED, weight=13, align="center")
    # sweat drops flying off
    for (x, y, s) in [(58, 262, 0.9), (138, 206, 0.65)]:
        outlined_poly([(x, y - 44 * s), (x + 26 * s, y + 18 * s),
                       (x - 26 * s, y + 18 * s)], BLUE_DROP, line=5)
        circle(x, y + 16 * s, 24 * s, BLUE_DROP)
        circle(x - 8 * s, y + 8 * s, 7 * s, WHITE)
    # replies pill overlapping the bezel -- the punchline counter
    outlined_rrect(676, 452, 990, 522, 34, YELLOW, line=7)
    draw_text("47 REPLIES!", 833, 468, 36, INK, weight=10, align="center")
    # letters escaping from the squashed keys, in little bubbles
    for (ch, x, y) in [('a', 148, 724), ('s', 240, 688), ('d', 334, 720),
                       ('f', 428, 686), (';', 518, 722)]:
        outlined_ellipse(x, y, 32, 32, WHITE, line=5)
        draw_text(ch, x, y - 22, 44, INK, weight=10, align="center")


def render():
    background()
    monitor()
    cat_body_and_head()
    keyboard()
    arms_and_tail()
    extras()


# ---------------------------------------------------------------- PNG out
def downsample():
    """2x2 box downsample of the supersampled buffer -> 1024x1024 rows."""
    out = bytearray(W * H * 3)
    stride = SW * 3
    for y in range(H):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * W * 3
        for x in range(W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            j = o + x * 3
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1]
                          + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2]
                          + buf[i1 + 5]) >> 2
    return out


def write_png(path, pixels):
    raw = bytearray()
    row_len = W * 3
    for y in range(H):
        raw.append(0)  # filter: none
        raw += pixels[y * row_len:(y + 1) * row_len]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    render()
    pixels = downsample()
    out_dir = "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "entry.png")
        size = write_png(path, pixels)
    except OSError:
        path = os.path.join(os.getcwd(), "entry.png")
        size = write_png(path, pixels)
    print(f"wrote {path} ({W}x{H}, {size} bytes)")


if __name__ == "__main__":
    main()
