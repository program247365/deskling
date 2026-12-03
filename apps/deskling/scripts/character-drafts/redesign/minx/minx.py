#!/usr/bin/env python3
"""Redesign draft of Minx for Deskling: a black cat with amber eyes and a thing for pumpkins.

    python3 -I minx.py             # 1x frames, manifest and contact sheets into out/
    python3 -I minx.py --aseprite  # also builds minx.aseprite next to this script

Frames are composed from string-art parts (tail, far legs, torso, near legs, head) so the body can
bob, the head can lag and the tail can follow through. "." is transparent; every other character is
a PALETTE key. 27 x 18, feet on row 17, facing right.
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

PALETTE = {
    "a": "#1b1928",  # fur, deepest: belly underside, far-side shadow
    "b": "#2a2740",  # fur, base: the body
    "c": "#464168",  # fur, lit: top planes, near legs; also a quiet shadow-side rim on face and chest
    "d": "#7d72a4",  # rim light, up-left edges only: tail tip, left ear, back of head, shoulder
    "E": "#e9b03a",  # eyes, and the menubar icon holes: used for nothing else in stand
    "p": "#e88fb4",  # nose and inner ears
    "o": "#e8862a",  # pumpkin
    "O": "#b4561c",  # pumpkin ribs and shade
    "y": "#f7b955",  # pumpkin highlight
    "g": "#5e9a3c",  # stem and leaf
    "G": "#3b6a2e",  # stem shade
    "s": "#c9ced6",  # dust, think dots
    "Y": "#f8d45a",  # sparkles
    "h": "#e2556b",  # heart
}

# ---------------------------------------------------------------- parts
def part(art):
    rows = art.strip("\n").split("\n")
    for r in rows:
        for ch in r:
            assert ch == "." or ch in PALETTE, f"unknown pixel {ch!r} in {r!r}"
    return rows

def blank():
    return [["."] * W for _ in range(H)]

def stamp(g, piece, x, y):
    for j, row in enumerate(piece):
        for i, ch in enumerate(row):
            if ch != "." and 0 <= y + j < H and 0 <= x + i < W:
                g[y + j][x + i] = ch
    return g

def done(g):
    return ["".join(r) for r in g]

def patch(grid, *edits):
    """(x, y, text) edits on a finished frame; spaces leave pixels alone, "_" clears."""
    rows = [list(r) for r in grid]
    for x, y, text in edits:
        for i, ch in enumerate(text):
            if ch != " " and 0 <= y < H and 0 <= x + i < W:
                rows[y][x + i] = "." if ch == "_" else ch
    return ["".join(r) for r in rows]

HEADS = {  # 10 wide; taller heads grow upward from the same chin line. The right column is a
    # quiet #464168 shadow-side rim so the face front survives a dark desktop.
    "front": part("""
..d.....c.
.dpc...cpb
dccccccbbc
cccEcccEbc
cbbbbpbbbc
.abbbbbbb.
"""),
    "blink": part("""
..d.....c.
.dpc...cpb
dccccccbbc
cccddccddc
cbbbbpbbbc
.abbbbbbb.
"""),
    "happy": part("""
..d.....c.
.dpc...cpb
dccccccbbc
ccEEccEEbc
cbbbbpbbbc
.abbbbbbb.
"""),
    "up": part("""
.d.....c..
dpc...cpb.
cccEcccEbc
ccccbpbbbc
cbbbbbbbbc
.bbbbbbbc.
..abbbbb..
"""),
    "down": part("""
..d.....c.
.dpc...cpb
dccccccbbc
cccccccbbc
cccEcccEbc
.abbbpbbb.
"""),
    "tilt": part("""
.d........
dpc.....c.
dcccc..cpb
ccEcccbbbc
ccccccEbbc
.bbbbpbbc.
..abbbbb..
"""),
    "twitch": part("""
..d.......
.dpc....cb
dccccccbbc
cccEcccEbc
cbbbbpbbbc
.abbbbbbb.
"""),
}

def head_at(g, name, x, chin_y):
    """Stamps a head so its bottom row lands on chin_y."""
    h = HEADS[name]
    return stamp(g, h, x, chin_y - len(h) + 1)

# Torso, rows 8-13 when standing: neck, a lit back with a rim, a tucked belly between the legs.
TORSO = part("""
...........dcbbb.
..ddcccccccccbbbc
dcccccccccccbbbbc
cbbbbbbbbbbbbbbbc
bbbbbbbbbbbbbbbbc
.abbbb......bbbba
""")

TAIL = part("""
..dccc
.dc..b
.cb...
.cb...
.cb...
..cb..
..cb..
...cb.
....cb
""")

# In the air the tail streams out behind her instead of standing up.
TAIL_STREAM = part("""
d.....
.c....
.cb...
..cb..
...cb.
....cb
""")

def tail(sway=0):
    """The question-mark tail. sway shifts the top half sideways (follow-through)."""
    rows = []
    for j, r in enumerate(TAIL):
        s = sway if j < 5 else (sway // 2 if j < 7 else 0)
        r = ".." + r + ".."
        rows.append(r[2 - s:2 - s + len(TAIL[0]) + 2])
    return rows

# Legs: (hip x, width, colours left to right). Far legs mid tone, near legs lit.
LEGS = {"far_hind": (9, 1, "b"), "near_hind": (6, 2, "cb"), "far_fore": (17, 1, "b"), "near_fore": (19, 2, "cc")}

def leg(g, which, top, off=0, lifted=False, bottom=17):
    """A leg from row top down to bottom; the lower half steps off px. A lifted leg ends a row
    higher (bent, foot off the floor) but keeps all of itself."""
    x, w, cols = LEGS[which]
    if lifted:
        bottom -= 1
    n = bottom - top + 1
    for j in range(n):
        dx = off if j >= n // 2 else 0
        for i in range(w):
            if 0 <= top + j < H:
                g[top + j][x + dx + i] = cols[i]
    return g

def cat(head="front", dy=0, head_dy=None, head_dx=0, sway=0, legs=None, leg_bottom=17, stream=False):
    """Standing cat. dy moves torso, tail and head (negative is up); legs reach to leg_bottom."""
    head_dy = dy if head_dy is None else head_dy
    legs = legs or {}
    g = blank()
    if stream:
        stamp(g, TAIL_STREAM, sway, 5 + dy)
    else:
        stamp(g, tail(sway), 0, 2 + dy)
    top = 14 + dy
    for which in ("far_hind", "far_fore"):
        leg(g, which, top, *legs.get(which, (0, False)), bottom=leg_bottom)
    stamp(g, TORSO, 5, 8 + dy)
    for which in ("near_hind", "near_fore"):
        leg(g, which, top, *legs.get(which, (0, False)), bottom=leg_bottom)
    head_at(g, head, 16 + head_dx, 8 + head_dy)
    return done(g)

# ---------------------------------------------------------------- sitting
# Rows 9-17: a rounded haunch, the near foreleg straight down, the tail wrapped round the front.
SIT_BODY = part("""
..............cbbbbb....
.............dcbbbbbc...
............dccbbbbbc...
..........ddcccbbbbbbc..
.........dccccbbbbacbc..
.........cccccbbbbacc...
.........ccccbbbbbacc..d
.........cbbbbbbbaacc..c
.........abbbbbbbbaccbc.
""")
# The near foreleg leaves the floor; the far one shows behind it.
LEG_LIFTED = [(19, 13, "bc"), (19, 14, "b_"), (19, 15, "b_"), (19, 16, "b_"), (19, 17, "b_")]
ARMS = {  # (x, y, colours): shoulder to paw, two pixels wide
    "up": [(20, 12, "cb"), (21, 11, "cb"), (22, 10, "cb"), (22, 9, "cb"), (22, 8, "ccb"), (22, 7, "dcc")],
    "out": [(20, 12, "cb"), (21, 11, "cb"), (22, 10, "cbb"), (24, 9, "ccb"), (25, 8, "dc")],
    "reach": [(20, 12, "cbb"), (21, 11, "cc"), (23, 12, "cdc")],
    "pat": [(20, 12, "cbbb"), (23, 13, "cdc")],
}
# Perched, the tail hangs down the side of the pumpkin instead of hooking round her paws.
DANGLE = [(23, 15, "_"), (23, 16, "_"), (21, 17, "__"), (7, 17, "db"), (7, 18, "cb"), (7, 19, "cb"), (7, 20, "cb"), (8, 21, "cb")]

def sit(head="front", x=0, y=0, arm=None, swish=False, head_dy=0, dangle=False):
    """Sitting cat, moved by (x, y). arm raises the near forepaw; swish flicks the tail tip up."""
    g = blank()
    stamp(g, SIT_BODY, x, 9 + y)
    edits = []
    if dangle:
        edits += [(px + x, py + y, t) for px, py, t in DANGLE]
        if swish:
            edits += [(7 + x, 21 + y, "__"), (6 + x, 20 + y, "d")]
    elif swish:
        edits += [(23 + x, 14 + y, "d"), (23 + x, 15 + y, "c")]
    if arm:
        edits += [(px + x, py + y, t) for px, py, t in LEG_LIFTED]
        edits += [(px + x, py + y, t) for px, py, t in ARMS[arm]]
    g = [list(r) for r in patch(done(g), *edits)]
    head_at(g, head, 12 + x, 9 + y + head_dy)
    return done(g)

# ---------------------------------------------------------------- props and effects
PUMPKINS = [
    part("g"),
    part("""
.g
Gg
"""),
    part("""
.g.
oOo
"""),
    part("""
..g..
yoOoo
oOOOO
"""),
    part("""
.....gG....
.yyoOooOoo.
yyooOooOooO
oooOOooOOoO
.OOOOOOOOO.
"""),
]

PUMPKIN_CENTER = 21

def pumpkin_layer(size, wobble=0):
    p = PUMPKINS[size]
    g = blank()
    return done(stamp(g, p, PUMPKIN_CENTER - len(p[-1]) // 2 + wobble, H - len(p)))

def with_pumpkin(frame, size, wobble=0, behind=False):
    """behind: the cat is drawn over the pumpkin (sitting on it)."""
    layer = pumpkin_layer(size, wobble)
    return over(layer, frame) if behind else over(frame, layer)

def sparkle(g, x, y):
    return patch(g, (x + 1, y, "Y"), (x, y + 1, "YYY"), (x + 1, y + 2, "Y"))

def heart(g, x, y):
    return patch(g, (x, y, "h h"), (x, y + 1, "hhh"), (x + 1, y + 2, "h"))

def dust(g, x):
    return patch(g, (x, 17, "s"), (x - 1, 16, "s"))

def shift(grid, dx=0, dy=0):
    g = blank()
    for y, r in enumerate(grid):
        for x, ch in enumerate(r):
            if ch != "." and 0 <= x + dx < W and 0 <= y + dy < H:
                g[y + dy][x + dx] = ch
    return done(g)

def over(base, top):
    g = [list(r) for r in base]
    for y, r in enumerate(top):
        for x, ch in enumerate(r):
            if ch != ".":
                g[y][x] = ch
    return done(g)

# ---------------------------------------------------------------- animations
stand = cat()

# Walk: an 8-frame trot. Diagonal pairs swing together; the body rises as a leg passes under it,
# the head follows a frame late and the tail sways against the step.
CYCLE = [(1, False), (0, False), (0, False), (-1, False), (-1, True), (0, True), (1, True), (1, False)]
BOB = [0, -1, -1, 0, 0, -1, -1, 0]
SWAY = [0, -1, -1, 0, 0, 1, 1, 0]
def step(i, **kw):
    a, b = CYCLE[i % 8], CYCLE[(i + 4) % 8]
    return dict(legs={"near_fore": a, "far_hind": a, "far_fore": b, "near_hind": b}, **kw)
walk = [cat(dy=BOB[i], head_dy=BOB[i - 1], sway=SWAY[i - 1], **step(i)) for i in range(8)]

# Sitting down and getting up, so the seated acts don't pop out of the stand.
sit_down = [shift(cat(dy=1, **step(1)), -1), sit(head_dy=1)]
stand_up = [sit(head_dy=1), shift(cat(dy=1, **step(1)), -1)]

# Wave: sits, swings the near paw up past her chin and waves it side to side.
wave = (sit_down + [sit(arm="reach"), sit(arm="up")]
        + [sit("happy", arm="out")] * 2 + [sit("happy", arm="up")] * 2
        + [sit("happy", arm="out")] * 2 + [sit("happy", arm="up")] * 2
        + [sit(arm="reach"), sit()] + stand_up)

# Look-up: chin raised, ears back, eyes high in the face.
look_up = cat("up", head_dx=-1)

# Curious: notices something, tilts her head one way, leans in to sniff, an ear flicks.
lean = lambda h="down", s=0: cat(h, head_dx=1, head_dy=1, sway=s)
curious = ([stand] * 3 + [cat("blink")] + [stand] * 2 + [cat("tilt")] * 5 + [cat("tilt", sway=1)] * 2
           + [stand] + [lean()] * 2 + [lean(s=1), lean(s=-1)] * 2 + [cat("twitch")] * 2 + [stand] * 2)

# Think: sits, gazes up, tail tip taps, dots arrive one by one.
dots = lambda g, n: patch(g, *[(21 + 2 * i, 1, "s") for i in range(n)])
think = (sit_down + [dots(sit("up", swish=k < 2), n) for n in range(4) for k in range(4)]
         + [sit("blink"), sit("up")] + stand_up)

# Pumpkin: a sprout pops up by her paws. She backs off and sits to watch it swell, pats it,
# hops up and sits on top, very pleased, then hops down and it shrinks away.
LEFT, TOP = -8, 5
LEAP = {"near_fore": (1, False), "far_fore": (1, False), "near_hind": (-1, False), "far_hind": (-1, False)}
grow = ([with_pumpkin(stand, 0)] * 2 + [with_pumpkin(cat("down", head_dy=1), 0)] * 3
        + [with_pumpkin(cat("down", head_dy=1), 1)] * 2 + [with_pumpkin(cat("tilt"), 1)] * 3
        + [with_pumpkin(shift(cat(**step(4)), -2), 1), with_pumpkin(shift(cat(**step(6)), -3), 2),
           with_pumpkin(sit(x=LEFT, head_dy=1), 2), with_pumpkin(sit(x=LEFT), 2)])
watch = ([with_pumpkin(sit("down", x=LEFT), 3)] * 3 + [with_pumpkin(sit("front", x=LEFT), 4)] * 2
         + [with_pumpkin(sit("tilt", x=LEFT), 4)] * 4)
pat = []
for wob in (0, 1):
    pat += [with_pumpkin(sit(x=LEFT, arm="reach"), 4), with_pumpkin(sit(x=LEFT, arm="pat"), 4, wob),
            with_pumpkin(sit(x=LEFT, arm="pat"), 4, -wob), with_pumpkin(sit(x=LEFT), 4)]
hop = [with_pumpkin(sit("front", x=LEFT, head_dy=1), 4)] * 2 + [
    with_pumpkin(sit("front", x=LEFT + 3, y=-3), 4),
    with_pumpkin(shift(cat("front", dy=-3, legs=LEAP, leg_bottom=13, stream=True), -2), 4, behind=True),
    with_pumpkin(sit("front", x=TOP - 1, y=-4, dangle=True), 4, behind=True)]
perched = lambda h="happy", **kw: with_pumpkin(sit(h, x=TOP, y=-4, dangle=True, **kw), 4, behind=True)
on_top = ([perched("front", head_dy=1)] + [perched("front")] * 2 + [perched()] * 3
          + [heart(perched(), 13, 1)] * 3 + [heart(perched(swish=True), 13, 0)] * 3 + [perched("front")] * 2)
down = [with_pumpkin(sit("front", x=1, y=-3), 4), with_pumpkin(sit("front", x=LEFT + 2, y=-1), 4),
        with_pumpkin(sit("front", x=LEFT, head_dy=1), 4), with_pumpkin(sit(x=LEFT), 4)]
shrink = ([with_pumpkin(sit("down", x=LEFT), 3)] * 2 + [with_pumpkin(sit("down", x=LEFT), 2)] * 2
          + [with_pumpkin(sit("tilt", x=LEFT), 1)] * 2 + [with_pumpkin(sit("tilt", x=LEFT), 0)] * 2
          + [sit("blink", x=LEFT), sit(x=LEFT), shift(cat(**step(2)), -3), shift(cat(**step(0)), -1), stand])
pumpkin_act = grow + watch + pat + hop + on_top + down + shrink

# Celebrate: sinks into a crouch, springs up with legs flung wide and the tail streaming,
# hangs a beat with sparkles, lands in a squash and kicks up dust.
low, lower = cat("happy", dy=1), cat("happy", dy=2)
spread = {"near_fore": (1, False), "far_fore": (1, False), "near_hind": (-1, False), "far_hind": (-1, False)}
air = lambda up, sw=0: cat("happy", dy=-up, legs=spread, leg_bottom=17 - up - 1, sway=sw, stream=True)
celebrate = [stand, low, lower, lower, air(2), air(3), sparkle(sparkle(air(3, 1), 6, 0), 23, 10),
             sparkle(sparkle(air(3, 1), 5, 1), 24, 11), air(1), dust(dust(lower, 5), 23), low,
             cat("happy"), cat("happy"), cat("happy", sway=1), cat("happy", sway=1), stand]

ANIMATIONS = {
    "walk": walk,
    "stand": [stand],
    "wave": wave,
    "look-up": [look_up],
    "curious": curious,
    "think": think,
    "pumpkin": pumpkin_act,
    "celebrate": celebrate,
}

# ---------------------------------------------------------------- rendering
def rgb(hexcolor):
    return tuple(int(hexcolor[i:i + 2], 16) for i in (1, 3, 5))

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
            glyph = FONT.get(ch, FONT[" "])
            for gy, row in enumerate(glyph):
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

def contact_sheet(path, bg, ink, scale=6, per_row=12):
    cell_w, cell_h, pad, label_w = W * scale, H * scale, 10, 170
    lines = []
    for name, frames in ANIMATIONS.items():
        items = runs(frames)
        for k in range(0, len(items), per_row):
            lines.append((name if k == 0 else "", items[k:k + per_row]))
    cols = max(len(r) for _, r in lines)
    c = Canvas(label_w + cols * (cell_w + pad) + pad, len(lines) * (cell_h + 30) + pad, bg)
    floor = tuple(max(0, min(255, v + (-24 if bg == LIGHT else 24))) for v in bg[:3]) + (255,)
    for ri, (name, items) in enumerate(lines):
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

def soften_edges(grid):
    """#1b1928 is darker than a dark desktop, so it never sits on the silhouette edge."""
    rows = [list(r) for r in grid]
    for y in range(H):
        for x in range(W):
            if grid[y][x] == "a" and any(not (0 <= x + dx < W and 0 <= y + dy < H) or grid[y + dy][x + dx] == "."
                                         for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                rows[y][x] = "b"
    return ["".join(r) for r in rows]

ANIMATIONS = {name: [soften_edges(g) for g in frames] for name, frames in ANIMATIONS.items()}
stand = ANIMATIONS["stand"][0]
CHECK = [ANIMATIONS[t][i] for t, i in (("stand", 0), ("look-up", 0), ("walk", 2), ("wave", 6), ("pumpkin", 41), ("celebrate", 6))]

def main():
    onex_dir = os.path.join(OUT, "1x")
    os.makedirs(onex_dir, exist_ok=True)
    for f in os.listdir(onex_dir):
        if f.endswith(".png"):
            os.remove(os.path.join(onex_dir, f))
    manifest = {"tags": [], "frames": []}
    for name, frames in ANIMATIONS.items():
        start = len(manifest["frames"])
        for grid in frames:
            assert len(grid) == H and all(len(r) == W for r in grid), name
            one = Canvas(W, H)
            one.sprite(grid, 0, 0, 1)
            p = os.path.join(onex_dir, f"{len(manifest['frames']):03d}.png")
            one.save(p)
            manifest["frames"].append(p)
        manifest["tags"].append({"name": name, "from": start, "to": len(manifest["frames"]) - 1})
    assert sum(r.count("E") for r in stand) == 2, "stand must show exactly two amber eye pixels"
    contact_sheet(os.path.join(OUT, "contact-sheet-light.png"), LIGHT, (40, 40, 44, 255))
    contact_sheet(os.path.join(OUT, "contact-sheet-dark.png"), DARK, (220, 220, 225, 255))
    actual_size(os.path.join(OUT, "actual-1x.png"), 1, CHECK)
    actual_size(os.path.join(OUT, "actual-2x.png"), 2, CHECK)
    for scale in (1, 3):  # dark desktop, light desktop, white
        bgs = [DARK, LIGHT, (255, 255, 255, 255)]
        cw, ch = (W + 6) * scale, (H + 6) * scale
        c = Canvas(len(CHECK) * cw + 6 * scale, 3 * ch)
        for b, bg in enumerate(bgs):
            c.rect(0, b * ch, c.w, ch, bg)
            for i, g in enumerate(CHECK):
                c.sprite(g, 6 * scale + i * cw, b * ch + 3 * scale, scale)
        c.save(os.path.join(OUT, f"three-bg-{scale}x.png"))
    with open(os.path.join(OUT, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print(f"{len(manifest['frames'])} frames in {len(manifest['tags'])} tags -> {OUT}")
    for t in manifest["tags"]:
        print(f"  {t['name']}: {t['from']}-{t['to']} ({t['to'] - t['from'] + 1})")

    if "--aseprite" in sys.argv:
        target = os.path.join(HERE, "minx.aseprite")
        subprocess.run([ASEPRITE, "-b", "--script-param", f"manifest={os.path.join(OUT, 'manifest.json')}",
                        "--script-param", f"out={target}", "--script",
                        os.path.join(os.path.dirname(HERE), "build-aseprite.lua")], check=True)

if __name__ == "__main__":
    main()
