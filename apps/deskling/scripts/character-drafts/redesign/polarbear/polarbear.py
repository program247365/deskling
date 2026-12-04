#!/usr/bin/env python3
"""Nook (id polarbear), redesign draft: a cream-white polar bear on four legs with a red scarf.

    python3 -I polarbear.py              # out/1x/NNN.png, out/manifest.json, contact sheets
    python3 -I polarbear.py --aseprite   # also builds polarbear.aseprite next to this file

Frames are assembled from parts so the whole bear moves with his feet: far legs, body (torso + neck +
scarf band), near legs, head, scarf tail. Each part is string art, one character per pixel, "." clear.
The canvas is 27 x 18, floor on row 17, facing right. 12fps, one frame per tick: holds are repeats.
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import zlib

W, H = 27, 18
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
ASEPRITE = shutil.which("aseprite") or "/Applications/Aseprite.app/Contents/MacOS/aseprite"
BUILD_LUA = os.path.join(os.path.dirname(HERE), "build-aseprite.lua")

PALETTE = {
    "E": "#a9b8d2",  # rim: the cool edge where fur turns away from the light, so he holds on a white desktop
    "H": "#fbfcfe",  # fur highlight: near-white, a patch inside the lit top-left
    "W": "#eef0f4",  # fur: cool white
    "S": "#bfc8d8",  # fur shadow: cool grey-blue, belly band, under the head, far legs
    "D": "#8592ab",  # deep shadow: belly line, paw soles, far-leg back edge
    "K": "#131414",  # eye: the cast's near-black (menubar icon hole); nothing else in the stand frame
    "N": "#3d4253",  # nose: dark slate, deliberately not K so the icon doesn't punch it out
    "R": "#d8434b",  # scarf red, kept from the original
    "r": "#9e2a33",  # scarf shade
    "Q": "#f07a5e",  # scarf highlight, warm
    "P": "#f0a7b6",  # blush (pet, wake)
    "h": "#e2556b",  # heart (pet)
    "z": "#9fb3d6",  # sleep z's
}

# ---------------------------------------------------------------- helpers
def blank():
    return [["."] * W for _ in range(H)]

def put(g, x, y, ch):
    if ch not in " ." and 0 <= y < H and 0 <= x < W:
        assert ch in PALETTE, ch
        g[y][x] = ch

def blit(g, art, x, y, tilt=0):
    """Draws string art at (x, y). tilt shears it: column c drops by round(tilt * c / 26) rows."""
    for j, row in enumerate(art):
        for i, ch in enumerate(row):
            put(g, x + i, y + j + col_dy(x + i, tilt), ch)

def col_dy(x, tilt):
    return round(tilt * x / 26)

def freeze(g):
    return rim(tuple("".join(r) for r in g))

def rim(grid):
    """The top of the silhouette is fur turning away from the light: the light shadow tone in broken runs, not a
    contour. The shadow mass below carries the shape. The body and head art carry their own hand-placed edge;
    this pass finishes generated shapes (sit, lie, legs)."""
    at = lambda x, y: grid[y][x] if 0 <= x < W and 0 <= y < H else "."
    g = [list(r) for r in grid]
    for y in range(H):
        for x in range(W):
            ch = grid[y][x]
            if ch not in "HW":
                continue
            if at(x, y - 1) == "." and y <= 13:
                flat = at(x - 1, y - 1) == "." and at(x + 1, y - 1) == "." and "." not in (at(x - 1, y), at(x + 1, y))
                g[y][x] = "W" if flat and x % 4 == 2 else "S"
            elif ch == "H" and "." in (at(x - 1, y), at(x + 1, y)):
                g[y][x] = "S"
    for y in range(1, H):
        for x in range(W):
            if g[y][x] == "H" and g[y - 1][x] in "ES":
                g[y][x] = "W"
    return tuple("".join(r) for r in g)

def patch(grid, *edits):
    """(x, y, text) edits on a finished frame; dots and spaces leave pixels alone."""
    g = [list(r) for r in grid]
    for x, y, text in edits:
        for i, ch in enumerate(text):
            put(g, x + i, y, ch)
    return freeze(g)

# ---------------------------------------------------------------- parts
# Torso and neck. The rump stands higher than the shoulders and a long neck carries a small head: polar-bear
# proportions. The big cream bean of a body is the mass that carries the read.
BODY = [
    "....SSWSSS.........",
    "..SSWWWWWWWSS......",
    ".SWWHHHHWWWWWSS....",
    ".SWHHHWWWWWWWWWSWS.",
    "SWWWWWWWWWWWWWWWWWS",
    "SWWWWWWWWWWWWWWWWWW",
    "SSWWWWSWWWWWWWWWWWW",
    "SSSWWSSSWWWWSSWWWSS",
    ".DSSSSSSSWSSSSSSSD.",
    "..DSDDSSDDDSDDSDD..",
]
BODY_Y = 4
# The scarf: a band round the base of the neck, knotted under the chin.
BAND = [
    "QR",
    "RR",
    "RR",
    "Rr",
    "rr",
]
BAND_X, BAND_Y = 15, 7
KNOT = [(17, 11, "RR"), (17, 12, "r")]

HEADS = {  # 9 x 7: crown cols 0-5 with both small ears on top, a brow step, a 3px blunt muzzle, nose col 8
    "stand": [
        ".S..ES...",
        "EWSSWS...",
        "EWWHWWE..",
        "WWWWKWWEN",
        "SWWWWWWWN",
        ".SSWWSSS.",
        "..SDDS...",
    ],
    "happy": [  # eye squeezed to an arc, blush
        ".S..ES...",
        "EWSSWS...",
        "EWWHKWE..",
        "WWWKWKWEN",
        "SWWWWPWWN",
        ".SSWWSSS.",
        "..SDDS...",
    ],
    "up": [  # tipped back on the neck, muzzle to the sky, eye rolled up
        "......EN.",
        "S..ES.WWN",
        "EWSWWEWWS",
        "EWWKWWWS.",
        "WWWWWWS..",
        "SSWSSS...",
        ".SDDS....",
    ],
    "closed": [  # asleep: a flat lid
        ".S..ES...",
        "EWSSWS...",
        "EWWHWWE..",
        "WWWKKWWEN",
        "SWWWWWWWN",
        ".SSWWSSS.",
        "..SDDS...",
    ],
    "yawn": [  # eyes shut, jaw dropped
        ".S..ES...",
        "EWSSWS...",
        "EWWHWWE..",
        "WWWKKWWEN",
        "SWWWWWDD.",
        ".SSWWSWWS",
        "..SDDS...",
    ],
}
HEAD_X, HEAD_Y = 17, 5

# Legs run from under the torso to the floor. A planted leg slants from hip to paw; a lifted leg bends, the
# paw tucked back under the knee, and keeps its full thickness. Near legs mid tone, far legs shadow tone.
NEAR_LEG = ("SWSD", "SWSDD")    # shaft row, paw row: lit off-centre, dark front edge, so it reads round, not outlined
FAR_LEG = ("SSD", "SSDD")
LEGS = {"NH": (2, True), "FH": (6, False), "FF": (10, False), "NF": (13, True)}  # left column at rest

def draw_leg(g, name, top, foot_dx=0, lift=0):
    x0, near = LEGS[name]
    shaft, paw = NEAR_LEG if near else FAR_LEG
    ground = 17 - lift
    n = ground - top + 1
    for i in range(n):
        t = i / (n - 1) if n > 1 else 1
        dx = round(foot_dx * t) - (1 if lift and i == n - 1 else 0)
        dx = max(dx, -x0)  # never clip the shaded back column off the canvas edge
        blit(g, [paw if i == n - 1 else shaft], x0 + dx, top + i)

# Scarf tail, from the band. Hanging at rest; while walking it streams back over the shoulder and flaps,
# two frames behind the body.
TAILS = {
    "hang": [(14, 9, "R"), (14, 10, "R"), (14, 11, "r"), (13, 12, "Rr")],
    "flat": [(15, 6, "R"), (12, 5, "rRR")],
    "up": [(15, 6, "R"), (14, 5, "R"), (13, 4, "Rr")],
    "down": [(15, 6, "R"), (13, 5, "RR"), (12, 6, "r")],
    "lift": [(15, 6, "R"), (13, 5, "RR"), (12, 4, "r")],
}

def bear(dy=0, head="stand", hdy=0, hdx=0, legs=None, tail="hang", tilt=0):
    """legs: {name: (foot_dx, lift)}. dy drops everything above the floor; tilt lowers the front (negative
    rears up)."""
    legs = legs or {}
    g = blank()
    top = BODY_Y + len(BODY) - 1 + dy
    for name in ("FH", "FF"):
        x0 = LEGS[name][0]
        draw_leg(g, name, top + col_dy(x0 + 1, tilt), *legs.get(name, (0, 0)))
    blit(g, BODY, 0, BODY_Y + dy, tilt)
    blit(g, BAND, BAND_X, BAND_Y + dy, tilt)
    for x, y, t in KNOT:
        blit(g, [t], x, y + dy, tilt)
    for x, y, t in TAILS[tail]:
        blit(g, [t], x, y + dy, tilt)
    for name in ("NH", "NF"):
        x0 = LEGS[name][0]
        draw_leg(g, name, top + col_dy(x0 + 1, tilt), *legs.get(name, (0, 0)))
    blit(g, HEADS[head], HEAD_X + hdx, HEAD_Y + dy + hdy + col_dy(22, tilt))
    return freeze(g)

def heart(grid, x, y):
    return patch(grid, (x, y, "h.h"), (x, y + 1, "hhh"), (x + 1, y + 2, "h"))

# ---------------------------------------------------------------- animations
stand = bear()

# Walk: lateral four-beat, near hind -> near fore -> far hind -> far fore, a quarter cycle apart.
# Per leg: 5 frames planted (the paw sweeps back from +2 to -2), 3 in the air (lift off, swing high, reach).
PHASE = [(2, 0), (1, 0), (0, 0), (-1, 0), (-2, 0), (-2, 1), (0, 2), (2, 1)]
OFFSET = {"NH": 0, "NF": 2, "FH": 4, "FF": 6}
BOB = [0, 0, 1, 0, 0, 0, 1, 0]  # down when three feet are planted wide (frames 3, 7), up on the passes
TAIL_CYCLE = ["lift", "flat", "down", "down", "flat", "lift", "up", "up"]
walk = []
for f in range(8):
    legs = {n: PHASE[(f - o) % 8] for n, o in OFFSET.items()}
    walk.append(bear(BOB[f], legs=legs, hdy=BOB[(f - 1) % 8] - BOB[f], tail=TAIL_CYCLE[f]))

# Look-up (frame 0 is the pose the app holds): snout to the sky.
look_up = bear(head="up", hdy=-1)

# Poses off all fours (sitting up, lying down) are blocked in as filled ellipses and shaded from the top-left:
# top edge highlight, underside and right edge shadow, the floor contact deep shadow.
def ellipse(cx, cy, rx, ry):
    return {(x, y) for y in range(H) for x in range(W) if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1}

def shade(g, mask):
    top = {x: min(y for xx, y in mask if xx == x) for x, _ in mask}
    bot = {x: max(y for xx, y in mask if xx == x) for x, _ in mask}
    for x, y in mask:
        if (x, y - 1) not in mask or ((x - 1, y) not in mask and (x, y - 2) not in mask):
            ch = "H"
        elif y == 17:
            ch = "S" if x % 5 == 2 or x % 7 == 4 else "D"  # the ground contact, broken so it isn't one bar
        elif (x, y + 1) not in mask or ((x + 1, y) not in mask and (x, y + 2) not in mask):
            ch = "S"
        elif y >= bot[x] - (bot[x] - top[x]) // 3 + (0, 1, 0, 0, -1)[x % 5]:
            ch = "S"  # the underside, turned from the light; its upper edge wanders
        else:
            ch = "W"
        put(g, x, y, ch)

# Sitting up on his haunches: the wave pose. He sits back with his head over his rump, both hind feet stuck out
# in front on the floor and the far forepaw resting on them, so the raised near forepaw goes up in front of
# his face with clear air between them instead of vanishing on his white chest.
def sit(paw=None, head="happy"):
    g = blank()
    blit(g, ["SSSD", "SSDD"], 15, 16)                                                     # far hind foot
    shade(g, ellipse(6.5, 13.4, 6.6, 4.8) | ellipse(9.5, 9.6, 5, 5.4))
    blit(g, ["SWWWWS", "DDDDDD"], 11, 16)                                                 # near hind foot, forward
    for y in range(11, 16):                                                               # far foreleg, resting
        blit(g, ["SS"], 13 + (y - 11) // 2, y)
    blit(g, ["SSD"], 15, 15)
    blit(g, BAND, 9, 7)
    blit(g, ["R", "R", "r", "Rr"], 11, 9)                                                 # scarf end down the chest
    if paw:  # the near foreleg, a short thick limb from the shoulder (15, 11) to the paw, clear of the nose
        px, py = paw
        steps = max(abs(px - 15), abs(py - 11))
        for k in range(steps + 1):
            blit(g, ["WWW", "WWS", "WSS"], round(15 + (px - 15) * k / steps), round(11 + (py - 11) * k / steps) - 1)
        blit(g, [".WW.", "WWWW", "WWWS", ".SS."], px - 1, py - 2)
    else:
        blit(g, ["WWS", "WWS", "WWS", "WSD"], 12, 11)                                     # foreleg tucked to the chest
    blit(g, HEADS[head], 8, 2)
    put(g, 9, 2, "S")                                                                     # far ear, now in view
    return freeze(g)

# Halfway between all fours and sitting (or lying and standing): rump down, forelegs straight under the chest.
def prop(head="stand", hx=14, hy=4):
    g = blank()
    blit(g, ["SSD"] * 5 + ["SSDD"], 15, 12)                                               # far foreleg
    shade(g, ellipse(6.5, 13.6, 6.6, 4.4) | ellipse(12.5, 10, 6, 4.2))
    blit(g, ["SWWWWS", "DDDDDD"], 9, 16)                                                  # near hind foot
    blit(g, ["WWWS"] * 5 + ["WWWSD"], 16, 12)                                             # near foreleg
    blit(g, BAND, hx - 1, hy + 2)
    blit(g, HEADS[head], hx, hy)
    return freeze(g)

# Lying flat, legs tucked, chin on his forepaws. breath=1 is the in-breath: the back rises a row.
def lying(head="closed", breath=0, hdy=0):
    g = blank()
    body = ellipse(9, 14.6 - breath * 0.5, 9.4, 4.1 + breath * 0.5)
    shade(g, body)
    blit(g, ["SSSSSD"], 21, 17)                                                           # far forepaw, out ahead
    blit(g, ["SWWWWWWWS", "DDSDDDSD"], 15, 16)                                            # near forepaw under the chin
    blit(g, ["SSWS", "DDDD"], 0, 16)                                                      # hind foot, sole back
    blit(g, ["Rr", "rr", "rr"], 15, 11 - breath)                                          # scarf band
    blit(g, HEADS[head], 17, 9 + hdy)
    blit(g, ["RR", "r"], 17, 14 - breath)                                                 # knot
    return freeze(g)

# Wave: sits back, then paddles the raised paw left and right above his head.
wave_a, wave_b = sit((21, 5)), sit((21, 8))
settle = prop(hx=13, hy=3)
wave = [bear(1, legs={"NF": (1, 1)}), settle, sit(head="stand"), wave_a, wave_a, wave_b, wave_b,
        wave_a, wave_a, wave_b, wave_b, sit(head="stand"), settle, bear(1)]

# Pet: leans into the hand, eyes squeezed shut, a squash, and a heart drifting up beside his head.
lean = bear(1, head="happy")
glad = bear(head="happy")
pet = [glad, lean, heart(lean, 22, 3), heart(lean, 22, 3), heart(glad, 22, 2), heart(glad, 22, 2),
       heart(lean, 23, 1), heart(lean, 23, 1), heart(glad, 23, 0), glad, glad, stand]

# Nap: a slow two-second breath, z's drifting up from his nose.
z_small = lambda g, x, y: patch(g, (x, y, "zz"), (x + 1, y + 1, "z"), (x + 1, y + 2, "zz"))
z_big = lambda g, x, y: patch(g, (x, y, "zzzz"), (x + 2, y + 1, "z"), (x + 1, y + 2, "z"), (x, y + 3, "zzzz"))
out_breath, in_breath = lying(), lying(breath=1)
nap = ([out_breath] * 6 + [in_breath] * 6 + [z_small(out_breath, 21, 6)] * 6
       + [z_big(z_small(in_breath, 21, 5), 23, 0)] * 6)

# Wake: an eye opens, a blink, chin up, a big yawn, then up onto all fours with a front-end-down stretch.
awake = lying("stand")
wake = ([awake] * 3 + [out_breath] + [awake] * 3 + [lying("stand", hdy=-1)] * 2 + [lying("yawn", hdy=-1)] * 3
        + [prop("yawn", hx=17, hy=6)] * 2 + [bear(3, legs={"NH": (-1, 0), "FH": (-1, 0)})] + [bear(2)]
        + [bear(-1, tilt=6, hdy=1, head="happy", legs={"NF": (3, 0), "FF": (3, 0)})] * 4
        + [bear(1)] + [stand] * 2)

ANIMATIONS = {
    "walk": walk,
    "stand": [stand],
    "wave": wave,
    "look-up": [look_up],
    "pet": pet,
    "nap": nap,
    "wake": wake,
}

# ---------------------------------------------------------------- rendering
def rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))

COLORS = {k: rgb(v) for k, v in PALETTE.items()}

def write_png(path, width, height, pixels):
    raw = b"".join(b"\0" + bytes(c for px in row for c in px) for row in pixels)
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))

class Canvas:
    def __init__(self, width, height, bg=(0, 0, 0, 0)):
        self.w, self.h = width, height
        self.px = [[bg] * width for _ in range(height)]

    def rect(self, x, y, w, h, color):
        for yy in range(max(0, y), min(self.h, y + h)):
            for xx in range(max(0, x), min(self.w, x + w)):
                self.px[yy][xx] = color

    def sprite(self, grid, x, y, scale):
        for gy, row in enumerate(grid):
            for gx, ch in enumerate(row):
                if ch != ".":
                    self.rect(x + gx * scale, y + gy * scale, scale, scale, COLORS[ch] + (255,))

    def text(self, s, x, y, scale, color):
        for ch in s.upper():
            for gy, row in enumerate(FONT.get(ch, FONT[" "])):
                for gx, bit in enumerate(row):
                    if bit == "#":
                        self.rect(x + gx * scale, y + gy * scale, scale, scale, color)
            x += 4 * scale

    def save(self, path):
        write_png(path, self.w, self.h, self.px)

FONT = {  # 3 x 5
    " ": ["...", "...", "...", "...", "..."], "-": ["...", "...", "###", "...", "..."],
    "A": [".#.", "#.#", "###", "#.#", "#.#"], "B": ["##.", "#.#", "##.", "#.#", "##."],
    "C": [".##", "#..", "#..", "#..", ".##"], "D": ["##.", "#.#", "#.#", "#.#", "##."],
    "E": ["###", "#..", "##.", "#..", "###"], "F": ["###", "#..", "##.", "#..", "#.."],
    "G": [".##", "#..", "#.#", "#.#", ".##"], "H": ["#.#", "#.#", "###", "#.#", "#.#"],
    "I": ["###", ".#.", ".#.", ".#.", "###"], "K": ["#.#", "#.#", "##.", "#.#", "#.#"],
    "L": ["#..", "#..", "#..", "#..", "###"], "N": ["#.#", "###", "###", "#.#", "#.#"],
    "O": [".#.", "#.#", "#.#", "#.#", ".#."], "P": ["##.", "#.#", "##.", "#..", "#.."],
    "R": ["##.", "#.#", "##.", "#.#", "#.#"], "S": [".##", "#..", ".#.", "..#", "##."],
    "T": ["###", ".#.", ".#.", ".#.", ".#."], "U": ["#.#", "#.#", "#.#", "#.#", "###"],
    "V": ["#.#", "#.#", "#.#", "#.#", ".#."], "W": ["#.#", "#.#", "###", "###", "#.#"],
    "X": ["...", "#.#", ".#.", "#.#", "..."], "Y": ["#.#", "#.#", ".#.", ".#.", ".#."],
    "Z": ["###", "..#", ".#.", "#..", "###"], "M": ["#.#", "###", "###", "#.#", "#.#"],
    "0": ["###", "#.#", "#.#", "#.#", "###"], "1": [".#.", "##.", ".#.", ".#.", "###"],
    "2": ["##.", "..#", ".#.", "#..", "###"], "3": ["##.", "..#", ".#.", "..#", "##."],
    "4": ["#.#", "#.#", "###", "..#", "..#"], "5": ["###", "#..", "##.", "..#", "##."],
    "6": [".##", "#..", "###", "#.#", "###"], "7": ["###", "..#", ".#.", ".#.", ".#."],
    "8": ["###", "#.#", "###", "#.#", "###"], "9": ["###", "#.#", "###", "..#", "##."],
}

LIGHT, DARK = (236, 236, 238, 255), (30, 31, 34, 255)

def runs(frames):
    out = []
    for i, f in enumerate(frames):
        if out and out[-1][0] == f:
            out[-1][1] += 1
        else:
            out.append([f, 1, i])
    return out

def contact_sheet(path, bg, ink, scale=7):
    cell_w, cell_h, pad, label_w = W * scale, H * scale, 10, 150
    rows = [(name, runs(frames)) for name, frames in ANIMATIONS.items()]
    cols = max(len(r) for _, r in rows)
    c = Canvas(label_w + cols * (cell_w + pad) + pad, len(rows) * (cell_h + 30) + pad, bg)
    floor = tuple(max(0, min(255, v + (-24 if bg == LIGHT else 24))) for v in bg[:3]) + (255,)
    for ri, (name, items) in enumerate(rows):
        y = pad + ri * (cell_h + 30)
        c.text(name, pad, y + cell_h // 2 - 6, 3, ink)
        for ci, (grid, hold, first) in enumerate(items):
            x = label_w + ci * (cell_w + pad)
            c.rect(x, y + cell_h, cell_w, 2, floor)
            c.sprite(grid, x, y, scale)
            c.text(str(first) + (f"x{hold}" if hold > 1 else ""), x, y + cell_h + 6, 2, ink)
    c.save(path)

def actual_size(path, scale, frames):
    gap = 4 * scale
    w = len(frames) * (W * scale + gap) + gap
    c = Canvas(w, 2 * (H * scale + 2 * gap), LIGHT)
    c.rect(0, H * scale + 2 * gap, w, H * scale + 2 * gap, DARK)
    for band in range(2):
        y = gap + band * (H * scale + 2 * gap)
        for i, g in enumerate(frames):
            c.sprite(g, gap + i * (W * scale + gap), y, scale)
    c.save(path)

def main():
    onex = os.path.join(OUT, "1x")
    os.makedirs(onex, exist_ok=True)
    for f in os.listdir(onex):
        if f.endswith(".png"):
            os.remove(os.path.join(onex, f))
    manifest = {"tags": [], "frames": []}
    for name, frames in ANIMATIONS.items():
        start = len(manifest["frames"])
        for grid in frames:
            assert len(grid) == H and all(len(r) == W for r in grid)
            p = os.path.join(onex, f"{len(manifest['frames']):03d}.png")
            write_png(p, W, H, [[COLORS[ch] + (255,) if ch != "." else (0, 0, 0, 0) for ch in r] for r in grid])
            manifest["frames"].append(p)
        manifest["tags"].append({"name": name, "from": start, "to": len(manifest["frames"]) - 1})
    # The menubar icon punches out K pixels: the stand frame may use K only for the eye.
    assert sum(r.count("K") for r in stand) == 1
    with open(os.path.join(OUT, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    contact_sheet(os.path.join(OUT, "contact-sheet-light.png"), LIGHT, (40, 40, 44, 255))
    contact_sheet(os.path.join(OUT, "contact-sheet-dark.png"), DARK, (220, 220, 225, 255))
    distinct = [g for frames in ANIMATIONS.values() for g, _, _ in runs(frames)]
    actual_size(os.path.join(OUT, "actual-size-1x.png"), 1, distinct)
    actual_size(os.path.join(OUT, "actual-size-2x.png"), 2, distinct)
    print(f"{len(manifest['frames'])} frames, {len(distinct)} distinct, tags:",
          [(t["name"], t["from"], t["to"]) for t in manifest["tags"]])
    if "--aseprite" in sys.argv:
        target = os.path.join(HERE, "polarbear.aseprite")
        subprocess.run([ASEPRITE, "-b", "--script-param", f"manifest={os.path.join(OUT, 'manifest.json')}",
                        "--script-param", f"out={target}", "--script", BUILD_LUA], check=True)

if __name__ == "__main__":
    main()
