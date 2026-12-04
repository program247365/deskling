#!/usr/bin/env python3
"""Redesign draft of Sol for Deskling: frames as string art, rendered to PNGs (stdlib only).

    python3 -I sol.py             # 1x frames, manifest and contact sheets into out/
    python3 -I sol.py --aseprite  # also builds sol.aseprite next to this script

Sol is a little sun: a round gold body lit from the top-left, a crown of rays, stubby arms and legs.
"Up early, out late, warm about it." Every frame is put together from string-art parts (the body
disc, a squashed and a stretched disc for jumps) placed on the 27 x 18 canvas, with the rays, limbs,
face and effects drawn on top as small edits. The floor is row 17.
"""
import json
import math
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
    "H": "#fff1a6",  # highlight: pale butter yellow, top-left of the disc
    "L": "#ffd23f",  # light gold
    "M": "#f7a928",  # gold: Sol's signature body colour
    "E": "#f7a928",  # rim on the lit edge: the same gold, but it stays gold through the sunset
    "S": "#e8701f",  # shadow: orange (also the near arm and far leg)
    "D": "#c23d1f",  # deep shadow: red-orange rim at the bottom right (also the far arm)
    "R": "#f7a928",  # rays: the body gold, so they hold up on a white desktop; 1px off the disc
    "o": "#f08a1e",  # near leg and near arm: mid orange
    "K": "#131414",  # eyes (icon holes) and open mouths: the cast's near-black
    "m": "#8a2a16",  # mouth and brows: dark red-brown, so only the eyes punch through in the icon
    "r": "#e8483a",  # tongue
    "p": "#ff8a6a",  # blush: coral, as in the original
    "w": "#fffbe8",  # sparkles and thought dots
}

# ---------------------------------------------------------------- body parts (string art)
DISC = """
...LLLLM...
..LHLLLLM..
.LHHLLLLMM.
LLHLLLLLMMS
LLLLLLLMMMS
LLLLLLLLMMS
MLLLLLLLMSS
MMLLLLLMMSD
.MMMMMMMSD.
..MMMMSSD..
...SSDDD...
"""
SQUASH = """
....LLLLM....
..LHHHLLLMM..
.LHHHLLLLMMS.
LLHHLLLLLMMMS
LLLLLLLMMMMSS
MLLLLMMMMMSSD
.MMMMMMMMSSD.
..SMMMMSSSD..
....SSSDDD...
"""
STRETCH = """
...LLLM..
..LHHLLM.
.LHHHLLMM
.LHHLLLMM
LLHLLLLMS
LLLLLLMMS
MLLLLMMMS
MLLLMMMSS
MMMMMMMSD
.MMMMMSSD
..SMMSSD.
...SSDD..
"""

def parse(art):
    rows = art.strip("\n").split("\n")
    assert all(len(r) == len(rows[0]) for r in rows), art
    return rows

def rimmed(rows):
    """Light pixels on the silhouette edge drop one step to gold, so the lit side holds its shape on a
    white desktop; the pale highlight stays inside the disc."""
    out = [list(r) for r in rows]
    edge = lambda x, y: any(not (0 <= y + ey < len(rows) and 0 <= x + ex < len(rows[0])) or rows[y + ey][x + ex] == "."
                            for ex, ey in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    for y, r in enumerate(rows):
        for x, ch in enumerate(r):
            if ch in "LH" and edge(x, y):
                out[y][x] = "E"
    return ["".join(r) for r in out]

BODIES = {k: rimmed(parse(v)) for k, v in (("round", DISC), ("squash", SQUASH), ("stretch", STRETCH))}
# Where each body sits on the canvas in the standing pose (its top-left), so its bottom is row 13.
ORIGIN = {"round": (8, 3), "squash": (7, 5), "stretch": (9, 2)}

def blank():
    return [["."] * W for _ in range(H)]

def put(g, x, y, ch):
    if 0 <= x < W and 0 <= y < H:
        g[y][x] = ch

DUSK = {"H": "L", "L": "M", "M": "S", "S": "D", "R": "M"}  # one step toward red, for the sunset

# ---------------------------------------------------------------- the composer
def frame(body="round", dx=0, dy=0, face="smile", rays="A", ray_len=2, ray_lag=0,
          near_arm="down", far_arm="down", near_leg="plant", far_leg="plant", legs=True, airborne=False,
          fx=(), dusk=False, clear_top=False):
    """One pose. dy pushes the body down (positive = lower); legs reach from the hips to the floor.
    near_leg/far_leg: (foot x offset from the hip, lift in rows). rays: 'A', 'B' or a list of angles.
    ray_lag: extra pixels on the upper rays (they trail behind when the body drops)."""
    g = blank()
    art = BODIES[body]
    ox, oy = ORIGIN[body]
    ox, oy = ox + dx, oy + dy
    bw, bh = len(art[0]), len(art)
    cx, cy = ox + (bw - 1) / 2, oy + (bh - 1) / 2
    inside = lambda x, y: 0 <= y - oy < bh and 0 <= x - ox < bw and art[y - oy][x - ox] != "."

    # arms: chunky 2px limbs in the shadow tones (near S, far D), never the ray colour. Offsets are
    # from the shoulder pixel just off the body's side, on the lowest row where the body is widest.
    ARMS = {
        "down":     [(0, 0), (-1, 1), (0, 1)],                                   # tucked into the curve
        "fwd":      [(0, 0), (1, 0), (0, 1), (1, 1)],                            # mitten held out front
        "back":     [(0, 0), (-1, 1), (0, 1), (-1, 2)],                          # swung back under
        "wave_out": [(0, 0), (1, 0), (1, -1), (2, -1), (2, -2), (3, -2), (3, -3), (3, -4), (4, -4)],
        "wave_in":  [(0, 0), (1, 0), (1, -1), (2, -1), (1, -2), (2, -2), (1, -3), (2, -3), (1, -4)],
        "up":       [(0, 0), (1, 0), (1, -1), (2, -1), (2, -2), (3, -2), (3, -3)],
        "spread":   [(0, 0), (1, 0), (2, 0), (1, -1), (2, -1), (3, -1)],
        "fist":     [(0, 0), (1, 0), (1, -1), (2, -1), (2, -2), (3, -2)],
        "fist_hi":  [(0, 0), (1, 0), (1, -1), (1, -2), (2, -2), (2, -3), (3, -3)],
        "chin":     [(0, 0), (1, 0), (1, -1), (0, -2), (-1, -2), (-2, -2)],
    }
    sy = oy + bh - 4
    row = art[bh - 4]
    left, right = ox + len(row) - len(row.lstrip(".")) - 1, ox + len(row.rstrip("."))
    arm_px = {}
    # At rest both arms hang clear of the body with 1px of sky: a shoulder pixel, a 1px forearm, a mitt.
    # The far arm uses the same shapes mirrored, in the darker red so it reads as behind.
    NEAR_ARMS = {
        "down": [(0, 0), (1, 1), (1, 2), (2, 2)],
        "fwd":  [(0, 0), (1, 0), (2, 1), (3, 1)],
        "back": [(0, 0), (0, 1), (0, 2), (-1, 3), (0, 3)],
    }
    for pose, sx, sign, col in ((far_arm, left, -1, "D"), (near_arm, right, 1, "o")):
        offsets = NEAR_ARMS.get(pose, ARMS[pose])
        for ax, ay in offsets:
            arm_px[(sx + sign * ax, sy + ay)] = col
    near_arm_px = lambda x, y: any((x + ex, y + ey) in arm_px for ex in (-1, 0, 1) for ey in (-1, 0, 1))

    # rays: walk out from the centre, leave a 1px gap of sky after the body (the sun-icon read the
    # original had), then lay ray_len pixels
    angles = {"A": [90, 45, 135, 0, 180], "B": [68, 112, 22, 158], "none": []}[rays] if isinstance(rays, str) else rays
    for a in angles:
        n = ray_len + (ray_lag if 30 <= a <= 150 else 0)
        dxr, dyr = math.cos(math.radians(a)), -math.sin(math.radians(a))
        pts, r, last = [], 0.0, None
        while len(pts) < n + 1 and r < 20:
            r += 0.25
            x, y = round(cx + dxr * r), round(cy + dyr * r)
            if inside(x, y) or (x, y) == last:
                continue
            pts.append((x, y))
            last = (x, y)
        for x, y in pts[1:]:
            if near_arm_px(x, y):
                break  # an arm is in the way: the ray stops short rather than touch it
            put(g, x, y, "R")

    # legs: floor-anchored poses, (x from the hip, rows above the floor). A line runs from the hip
    # through the points; the last item is the toe. A lifted leg bends at the knee, never a bar.
    LEGS = {
        "plant": [(0, 0), (1, 0)], "front": [(2, 0), (3, 0)], "back": [(-2, 0), (-1, 0)],
        "mid_f": [(1, 0), (2, 0)], "mid_b": [(-1, 0), (0, 0)],
        "push": [(0, 1), (1, 0)],                   # heel up, toe still on the floor
        "tuck": [(1, 2), (0, 1)],                   # knee forward, shin hanging back under it
        "swing": [(0, 1), (1, 1)],                  # reaching forward, just off the floor
        "dangle": [(0, 1), (1, 1)],                 # in the air
        "kick": [(1, 2), (2, 2)],                   # in the air, knee up
    }
    def line(x0, y0, x1, y1, col):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for i in range(steps + 1):
            put(g, round(x0 + (x1 - x0) * i / steps), round(y0 + (y1 - y0) * i / steps), col)
    hip_y = oy + bh
    floor = min(H - 1, hip_y + 3) if airborne else H - 1  # in the air, legs keep their length
    if legs:
        base = int(cx) - dx  # leaning the body (dx) leaves the feet where they stand
        for hip_x, pose, col in ((base - 2, far_leg, "S"), (base + 2, near_leg, "o")):
            pose, shift = pose if isinstance(pose, tuple) else (pose, 0)  # (pose, feet moved this many px)
            pts = [(lx + shift, up) for lx, up in LEGS[pose]]
            px, py = hip_x, hip_y
            for i, (lx, up) in enumerate(pts):
                tx, ty = hip_x + lx, min(floor - up, H - 1)
                ty = max(ty, hip_y)
                if i < len(pts) - 1:
                    line(px, py, tx, ty, col)
                else:
                    put(g, tx, ty, col)
                px, py = tx, ty

    # body
    for y, row in enumerate(art):
        for x, ch in enumerate(row):
            if ch != ".":
                put(g, ox + x, oy + y, DUSK.get(ch, ch) if dusk else ch)
    if dusk:
        for y in range(H):
            for x in range(W):
                if g[y][x] == "R":
                    g[y][x] = "S"
    for (x, y), col in arm_px.items():
        put(g, x, y, col)

    # face, relative to the body centre; Sol faces right, so the face sits right of centre
    fx0, fy0 = int(cx), int(cy) - 1
    FACES = {
        "smile":  [(-1, 0, "K"), (3, 0, "K"), (0, 2, "m"), (2, 2, "m"), (1, 3, "m"), (-2, 2, "p"), (4, 2, "p")],
        "happy":  [(-2, 0, "K"), (-1, -1, "K"), (0, 0, "K"), (2, 0, "K"), (3, -1, "K"), (4, 0, "K"),
                   (0, 2, "m"), (1, 3, "m"), (2, 2, "m"), (-2, 2, "p"), (4, 2, "p")],
        "grin":   [(-2, 0, "K"), (-1, -1, "K"), (0, 0, "K"), (2, 0, "K"), (3, -1, "K"), (4, 0, "K"),
                   (0, 2, "K"), (1, 2, "K"), (2, 2, "K"), (0, 3, "K"), (1, 3, "r"), (2, 3, "K"), (1, 4, "K"),
                   (-2, 2, "p"), (4, 2, "p")],
        "up":     [(0, -2, "K"), (3, -2, "K"), (2, 0, "m"), (-1, -1, "p"), (4, -1, "p")],
        "think":  [(0, -1, "K"), (4, -1, "K"), (1, 2, "m"), (2, 2, "m"), (-1, 1, "p")],
        "sleepy": [(-2, 0, "K"), (-1, 0, "K"), (2, 0, "K"), (3, 0, "K"), (0, 2, "m"), (1, 3, "m"), (2, 2, "m"),
                   (-2, 2, "p"), (4, 2, "p")],
        "yawn":   [(-2, 0, "K"), (-1, 0, "K"), (2, 0, "K"), (3, 0, "K"), (1, 2, "K"), (0, 3, "K"), (1, 3, "r"),
                   (2, 3, "K"), (1, 4, "K")],
        "ready":  [(-1, 0, "K"), (3, 0, "K"), (0, 2, "K"), (1, 2, "K"), (2, 2, "K"), (1, 3, "r"),
                   (-2, 2, "p"), (4, 2, "p")],
        "wink":   [(-1, 0, "K"), (2, 0, "K"), (3, -1, "K"), (4, 0, "K"), (0, 2, "m"), (2, 2, "m"), (1, 3, "m"),
                   (-2, 2, "p"), (4, 2, "p")],
        "none":   [],
    }
    for fx1, fy1, ch in FACES[face]:
        put(g, fx0 + fx1, fy0 + fy1, ch)

    for x, y, ch in fx:
        put(g, x, y, ch)
    if clear_top:  # the app wants row 0 empty in stand and walk: the top ray loses its tip there
        assert all(ch in ".R" for ch in g[0])
        g[0] = ["."] * W
    return ["".join(r) for r in g]

def sparkle(x, y):
    return [(x, y - 1, "R"), (x - 1, y, "R"), (x, y, "w"), (x + 1, y, "R"), (x, y + 1, "R")]

def dots(n):  # thought bubbles rising to the right, between the side ray and the diagonal one, growing
    small, mid, big = [(21, 6)], [(23, 4), (24, 4)], [(24, 1), (25, 1), (24, 2), (25, 2)]
    return [(x, y, "S") for part in (small, mid, big)[:n] for x, y in part]

# ---------------------------------------------------------------- animations
STAND = frame(clear_top=True)

# Walk: contact and down with the body 1px low, passing and up with it high (the lifted leg tucked
# under); then the other foot. The rays ride with the body. Arms swing against the legs.
# Each foot stays on its own side of the body (near foot -1..+2 from its hip, far foot -2..0), so the
# legs never cross into one blob, and a planted foot slides back 1px a frame as the body passes over it.
walk = [
    frame(dy=1, near_leg=("plant", 2), far_leg=("plant", -2), near_arm="back", far_arm="fwd", clear_top=True),    # contact
    frame(dy=1, near_leg=("plant", 1), far_leg=("push", -2), near_arm="back", far_arm="fwd", clear_top=True),     # down
    frame(dy=0, near_leg=("plant", 0), far_leg=("tuck", -1), near_arm="down", far_arm="down", clear_top=True),    # pass (high)
    frame(dy=0, near_leg=("plant", -1), far_leg=("swing", 0), near_arm="down", far_arm="down", clear_top=True),   # up
    frame(dy=1, near_leg=("plant", -1), far_leg=("plant", 0), near_arm="fwd", far_arm="back", clear_top=True),    # contact
    frame(dy=1, near_leg=("push", -1), far_leg=("plant", -1), near_arm="fwd", far_arm="back", clear_top=True),    # down
    frame(dy=0, near_leg=("tuck", 0), far_leg=("plant", -1), near_arm="down", far_arm="down", clear_top=True),    # pass (high)
    frame(dy=0, near_leg=("swing", 1), far_leg=("plant", -2), near_arm="down", far_arm="down", clear_top=True),   # up
]

# Wave: arm swings up well above the shoulder, hand waggles out and in, body bobs with it.
w_out = frame(face="happy", near_arm="wave_out", rays=[90, 45, 135, 180])
w_in = frame(face="happy", near_arm="wave_in", rays=[90, 45, 135, 180], dy=0)
wave = [frame(face="happy", near_arm="fwd"), w_out, w_out, w_in, w_in, w_out, w_out, w_in, w_in,
        w_out, w_out, frame(face="smile", near_arm="fwd")]

# Look-up: frame 0 must be the eyes-up pose. The whole face slides up the disc and the body leans back.
look_up = [frame(face="up", dx=-1, rays=[90, 45, 135, 0, 180], near_arm="back", far_arm="back")]

# Think: eyes up and away, hand to the chin, thought dots rise one by one.
think_pose = lambda n: frame(face="think", near_arm="chin", rays="A", fx=dots(n))
think = [think_pose(0)] * 3 + [think_pose(1)] * 4 + [think_pose(2)] * 4 + [think_pose(3)] * 5 + \
        [frame(face="smile", rays="A", fx=dots(3))] * 2

# Celebrate: anticipation crouch, launch stretched, hang at the top with arms spread and the crown
# flaring, fall, squash on landing, settle.
crouch = frame(body="squash", dy=1, face="happy", near_arm="back", far_arm="back", rays="A", ray_len=1)
BURST = [0, 35, 145, 180, 215, 325, 70, 110]  # the full corona, only while the legs are off the floor
celebrate = [
    frame(face="happy"),
    crouch, crouch, crouch,
    frame(body="stretch", dy=0, face="grin", near_arm="up", far_arm="up", rays="A", ray_len=1,
          near_leg="plant", far_leg="plant", airborne=True),
    frame(dy=-3, face="grin", near_arm="up", far_arm="up", rays=BURST, ray_len=2, near_leg="kick", far_leg="kick",
          airborne=True),
    frame(dy=-3, face="grin", near_arm="spread", far_arm="spread", rays=BURST, ray_len=3, near_leg="dangle",
          far_leg="kick", airborne=True, fx=sparkle(3, 5) + sparkle(23, 4)),
    frame(dy=-3, face="grin", near_arm="spread", far_arm="spread", rays=BURST, ray_len=3, near_leg="dangle",
          far_leg="kick", airborne=True, fx=sparkle(2, 10) + sparkle(24, 9)),
    frame(dy=-2, face="grin", near_arm="up", far_arm="up", rays=BURST, ray_len=2, near_leg="dangle",
          far_leg="dangle", airborne=True, fx=[(2, 10, "w"), (24, 9, "w")]),
    frame(body="stretch", dy=0, face="grin", near_arm="up", far_arm="up", rays="A", ray_len=2,
          near_leg="plant", far_leg="plant", airborne=True),
    frame(body="squash", dy=1, face="happy", near_arm="spread", far_arm="spread", rays="A", ray_len=1),
    frame(body="squash", dy=0, face="happy", near_arm="down", far_arm="down", rays="A"),
    frame(face="grin", near_arm="fwd", rays="A"),
    frame(face="grin", near_arm="fwd", rays="A"),
    frame(face="happy", rays="A"),
    frame(face="happy", rays="A"),
]

# Sunset: a yawn, then Sol sinks below the floor line, reddening and pulling the rays in.
# A beat of night with only a glow on the horizon, then sunrise: crown first, eyes still shut,
# a stretch, and the smile back on.
def sink(dy, face="sleepy", rays="A", ray_len=1):
    return frame(dy=dy, face=face, rays=rays, ray_len=ray_len, near_arm="back", far_arm="back",
                 dusk=dy >= 4, legs=dy < 4)
glow = [(12, 17, "D"), (13, 17, "S"), (14, 17, "S"), (15, 17, "D")]
sunset = (
    [frame(face="smile")] * 2 + [frame(face="sleepy")] * 2 + [frame(face="yawn", rays="A", ray_len=3)] * 3 +
    [frame(face="sleepy")] * 2 +
    [sink(d) for d in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12)] +
    [frame(face="none", rays="none", legs=False, fx=glow, dy=20)] * 4 +
    [sink(d, rays="A", ray_len=2) for d in (12, 10, 8, 6, 4)] +
    [frame(dy=2, face="sleepy", rays="A", ray_len=2, near_arm="back", far_arm="back")] +
    [frame(dy=1, face="sleepy", rays="A", ray_len=2, near_arm="back", far_arm="back")] +
    [frame(body="stretch", dy=0, face="yawn", near_arm="up", far_arm="up", rays="A", ray_len=3)] * 3 +
    [frame(face="smile")] * 2
)

# Ready: up on its toes, fists up, bouncing like a boxer about to start the day.
ready = [
    frame(face="ready", near_arm="fist_hi", far_arm="fist", rays="A"),
    frame(face="ready", near_arm="fist_hi", far_arm="fist", rays="A"),
    frame(face="ready", dy=1, ray_lag=1, near_arm="fist", far_arm="fist_hi", rays="A"),
    frame(face="ready", dy=1, near_arm="fist", far_arm="fist_hi", rays="A"),
    frame(face="ready", near_arm="fist_hi", far_arm="fist", rays="A"),
    frame(face="ready", near_arm="fist_hi", far_arm="fist", rays="A"),
    frame(face="ready", dy=1, ray_lag=1, near_arm="fist", far_arm="fist_hi", rays="A"),
    frame(face="ready", dy=1, near_arm="fist", far_arm="fist_hi", rays="A"),
]

ANIMATIONS = {
    "walk": walk,
    "stand": [STAND],
    "wave": wave,
    "look-up": look_up,
    "think": think,
    "celebrate": celebrate,
    "sunset": sunset,
    "ready": ready,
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
    """Collapses consecutive repeats: [(grid, hold count, first index)]."""
    out = []
    for i, f in enumerate(frames):
        if out and out[-1][0] == f:
            out[-1][1] += 1
        else:
            out.append([f, 1, i])
    return out

def contact_sheet(path, bg, ink, scale=6, per_row=14):
    cell_w, cell_h, pad, label_w = W * scale, H * scale, 10, 150
    rows = []
    for name, frames in ANIMATIONS.items():
        items = runs(frames)
        for k in range(0, len(items), per_row):
            rows.append((name if k == 0 else "", items[k:k + per_row]))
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

def actual_size(path, scale):
    """Every distinct frame at the given scale, on light over dark, like a desktop."""
    distinct = [g for frames in ANIMATIONS.values() for g, _, _ in runs(frames)]
    gap = 4 * scale
    w = len(distinct) * (W * scale + gap) + gap
    c = Canvas(w, 2 * (H * scale + 2 * gap), LIGHT)
    c.rect(0, H * scale + 2 * gap, w, H * scale + 2 * gap, DARK)
    for band in range(2):
        y = gap + band * (H * scale + 2 * gap)
        for i, g in enumerate(distinct):
            c.sprite(g, gap + i * (W * scale + gap), y, scale)
    c.save(path)

def check():
    assert len(ANIMATIONS["stand"]) == 1
    assert list(ANIMATIONS)[:2] == ["walk", "stand"]
    for name, frames in ANIMATIONS.items():
        for g in frames:
            assert len(g) == H and all(len(r) == W for r in g), name
    # Menubar icon: only the eyes use #131414 in the standing frame.
    assert sum(r.count("K") for r in STAND) == 2, "stand frame must use K for the two eyes only"

def main():
    check()
    onex_dir = os.path.join(OUT, "1x")
    os.makedirs(onex_dir, exist_ok=True)
    for f in os.listdir(onex_dir):
        if f.endswith(".png"):
            os.remove(os.path.join(onex_dir, f))
    manifest = {"tags": [], "frames": []}
    for name, frames in ANIMATIONS.items():
        start = len(manifest["frames"])
        for grid in frames:
            one = Canvas(W, H)
            one.sprite(grid, 0, 0, 1)
            p = os.path.join(onex_dir, f"{len(manifest['frames']):03d}.png")
            one.save(p)
            manifest["frames"].append(p)
        manifest["tags"].append({"name": name, "from": start, "to": len(manifest["frames"]) - 1})
    contact_sheet(os.path.join(OUT, "contact-sheet-light.png"), LIGHT, (40, 40, 44, 255))
    contact_sheet(os.path.join(OUT, "contact-sheet-dark.png"), DARK, (220, 220, 225, 255))
    actual_size(os.path.join(OUT, "actual-size-1x.png"), 1)
    actual_size(os.path.join(OUT, "actual-size-2x.png"), 2)
    with open(os.path.join(OUT, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print(f"{len(manifest['frames'])} frames in {len(manifest['tags'])} tags -> {OUT}")
    print("\n".join(STAND))

    if "--aseprite" in sys.argv:
        target = os.path.join(HERE, "sol.aseprite")
        subprocess.run([ASEPRITE, "-b", "--script-param", f"manifest={os.path.join(OUT, 'manifest.json')}",
                        "--script-param", f"out={target}", "--script", BUILD_LUA], check=True)

if __name__ == "__main__":
    main()
