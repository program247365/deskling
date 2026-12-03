#!/usr/bin/env python3
"""Tiff, the moody leaf-green T-Rex: every frame as string art, stdlib only.

    python3 -I tiff.py             # out/1x/NNN.png, out/manifest.json, contact sheets
    python3 -I tiff.py --aseprite  # also builds the draft .aseprite with batch Aseprite

Tiff is built as a small rig: far leg, tail, torso, near leg, head, arm. Each frame places the
parts with offsets (body drop, tail lag, head tilt) so the whole body moves, not just the feet.
"""
import json, os, shutil, struct, subprocess, sys, zlib

W, H = 27, 18
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
REDESIGN = os.path.dirname(HERE)
ASEPRITE_OUT = os.path.join(os.path.dirname(REDESIGN), "tiff", "tiff.aseprite")
ASEPRITE = shutil.which("aseprite") or "/Applications/Aseprite.app/Contents/MacOS/aseprite"

COL = {"X": "#2e5e4e",  # deep teal: far leg, mouth line
       "D": "#3f8a4c",  # shadow green
       "G": "#6cc35a",  # leaf green, the body
       "L": "#a6dc62",  # warm highlight, top-left
       "B": "#d9ec9c",  # pale lime belly, claws
       "b": "#b2cf78",  # belly shadow
       "K": "#131414",  # eye only: the menubar icon punches these out
       "W": "#f6f4ec",  # teeth
       "p": "#e9b8cc",  # blush
       "r": "#d8434b",  # cross vein
       "s": "#c9ced6",  # steam, dust, think dots
       "y": "#f8d45a",  # sparkles
       "h": "#e2556b"}  # heart

# ---------------------------------------------------------------- parts (stand coordinates)
def part(x0, y0, rows):
    return [(x0 + i, y0 + j, ch) for j, r in enumerate(rows) for i, ch in enumerate(r) if ch != "."]

HEAD = part(14, 2, [".LLLLLLL....",
                    "LGGDDGGGLL..",
                    "GGGKGGGGGDG.",
                    "GGGGGGGGGGGG",
                    "GGGGXXXXXXXG",
                    "DGGGGWGWGWD.",
                    ".DGGGGGGD..."])
# Look-up: the skull tips back and the snout rises two pixels; the jaw hangs a little open.
HEAD_UP = part(14, 1, ["......LLLL..",
                       ".LLLLLGGGGLL",
                       "LGGDDGGGGGDG",
                       "GGGKGGGGGGG.",
                       "GGGGGGGGXXXX",
                       "GGGGGXXXXWG.",
                       "DGGGXXWGWD..",
                       ".DGGGGGD...."])
TORSO = part(9, 9, ["....LGGGBBBDD",
                    "LLLGGGGGGBBBD",
                    "GGGGGGGGGGBBD",
                    "GGGGGGGGGGBBb",
                    "DGGGGGGGGGBb.",
                    ".DGGGGGGGDb.."])
TAIL = part(0, 11, ["....LLLLG",
                    ".LLGGGGGG",
                    "...DDDDDD"])

def tail_part(lag):
    """lag -1/0/+1 bends the tip (x<4) up or down; the root stays on the body."""
    return [(x, y + (lag if x < 4 else 0), c) for x, y, c in TAIL]

# Arm: mid green, shadow underneath only, two pale claws touching the hand.
ARMS = {
    "rest": part(22, 10, ["GG.", "DGB", ".B."]),
    "low":  part(22, 10, ["G..", "DG.", ".BB"]),
    "mid":  part(22, 9,  ["..BB", "GGG.", "DD.."]),
    "out":  part(22, 8,  ["...B", "..GB", "GGD.", "DD.."]),
    "up":   part(22, 7,  ["..B.", "..GB", ".GD.", "GD.."]),
}

NEAR_THIGH = [".LLLG..",
              "LGGGGGD",
              "LGGGGGD",
              ".DGGGD."]
FAR_THIGH = [".DD.",
             "XDDX",
             ".XX."]
SHADE_FAR = str.maketrans("GDL", "DXD")

def leg(side, pose, dy, dx=0):
    """A whole leg. Planted poses reach row 17 whatever the body drop; airborne ones hang."""
    near = side == "near"
    shift = {"back": -2, "mid": 0, "fwd": 2, "tuck": 1, "trail": -2}[pose] + dx
    if near:
        tx, ty, thigh, kx = 10 + shift // 2, 12 + dy, NEAR_THIGH, 13 + shift
    else:
        tx, ty, thigh, kx = 7 + shift // 2, 13 + dy, FAR_THIGH, 9 + shift
    px = part(tx, ty, thigh)
    ky = ty + len(thigh) - 1
    if pose in ("back", "mid", "fwd"):
        lean = {"back": -1, "mid": 0, "fwd": 1}[pose]
        for i, y in enumerate(range(ky + 1, 17)):
            px += part(kx + lean * i, y, ["DGD"])
        foot_x = kx + lean * max(0, 16 - ky) + (0 if pose != "back" else -1)
        px += part(foot_x, 17, ["DGGGGG"] if pose != "back" else ["DGGGG"])
    elif pose == "tuck":   # knee up and forward, shin folded back, toes hanging
        px += part(kx, ky + 1, ["DGGD", ".DGGG"])
    else:                   # trail: leg swung back, bent at the knee, toes pointing down
        px += part(kx - 1, ky + 1, ["DGD.", "DGGG"])
    if not near:
        px = [(x, y, c.translate(SHADE_FAR)) for x, y, c in px]
    return px

# ---------------------------------------------------------------- faces (edits on the head)
def face(head_px, kind):
    g = {(x, y): c for x, y, c in head_px}
    def put(x, y, s):
        for i, ch in enumerate(s):
            if ch != " " and (x + i, y) in g:
                g[(x + i, y)] = ch
    if kind == "angry":    # brow slammed down, teeth gritted, vein on the back of the skull
        put(17, 3, "DK"); put(17, 6, "XWWWWWWX"); put(19, 7, "G G G")
        put(14, 3, "r"); put(15, 4, "r"); put(14, 5, "r")  # small zigzag vein on the back of the skull
    elif kind == "happy":  # arched eye, grin, blush
        put(17, 3, "K"); put(16, 4, "K K"); put(17, 4, "G"); put(16, 5, "p")
    return [(x, y, c) for (x, y), c in g.items()]

# ---------------------------------------------------------------- frame builder
def frame(dy=0, near="mid", far="back", face_kind="plain", head="norm", hx=0, hy=0, tail=0,
          arm="rest", ax=0, ay=0, near_dx=0, far_dx=0, fx=()):
    """dy: whole-body drop (+down). hx/hy: head offset on top of dy. tail: tip lag. fx: effects."""
    hp = face(HEAD if head == "norm" else HEAD_UP, face_kind if head == "norm" else "plain")
    layers = [
        leg("far", far, dy, far_dx),
        [(x, y + dy, c) for x, y, c in tail_part(tail)],
        [(x, y + dy, c) for x, y, c in TORSO],
        leg("near", near, dy, near_dx),
        # when the head lifts, its bottom row stays behind as the stretched neck
        [(x + hx, y + dy, c) for x, y, c in hp if y == 8] if hy < 0 else [],
        [(x + hx, y + dy + hy, c) for x, y, c in hp],
        [(x + ax, y + dy + ay, c) for x, y, c in ARMS[arm]],
    ]
    rows = [["."] * W for _ in range(H)]
    for layer in layers:
        for x, y, c in layer:
            if 0 <= x < W and 0 <= y < H:
                rows[y][x] = c
    for f in fx:
        for x, y, c in f(dy + hy, hx):
            if 0 <= x < W and 0 <= y < H:
                rows[y][x] = c
    return ["".join(r) for r in rows]

# effects: functions of (head dy, head dx) so they ride with the body
def steam(phase):
    pts = {0: [(12, 2, "s"), (11, 2, "s"), (12, 1, "s"), (25, 2, "s"), (26, 2, "s"), (25, 1, "s")],
           1: [(11, 1, "s"), (10, 1, "s"), (11, 0, "s"), (26, 0, "s"), (25, 0, "s")],
           2: [(10, 0, "s"), (26, 0, "s")]}[phase]
    return lambda dy, dx: [(x + dx, y + dy, c) for x, y, c in pts]
def dust(x):
    return lambda dy, dx: [(x - 2, 17, "s"), (x - 3, 16, "s"), (x + 6, 17, "s"), (x + 7, 16, "s")]
def sparkle(x, y):
    return lambda dy, dx: [(x + 1, y, "y"), (x, y + 1, "y"), (x + 1, y + 1, "y"), (x + 2, y + 1, "y"), (x + 1, y + 2, "y")]
def twinkle(x, y):
    return lambda dy, dx: [(x, y, "y")]
def heart(x, y):  # floats in place while he bounces under it
    return lambda dy, dx: [(x, y, "h"), (x + 2, y, "h"), (x, y + 1, "h"), (x + 1, y + 1, "h"), (x + 2, y + 1, "h"), (x + 1, y + 2, "h")]
def dots(n):
    return lambda dy, dx: [(19 + 2 * i, 0, "s") for i in range(n)]

# ---------------------------------------------------------------- animations
A = dict(face_kind="angry")
P = dict(face_kind="happy")

# Stomp: contact, down (body drops, dust, steam), passing (body rises, other leg tucks), reach.
stomp = [
    frame(0, near="fwd", far="back", tail=0, arm="low", fx=[steam(2)], **A),
    frame(1, near="fwd", far="back", tail=-1, hy=1, arm="low", fx=[dust(15), steam(0)], **A),
    frame(0, near="mid", far="tuck", tail=1, fx=[steam(1)], **A),
    frame(-1, near="back", far="tuck", far_dx=2, tail=0, arm="rest", fx=[steam(2)], **A),
    frame(0, near="back", far="fwd", tail=0, arm="low", fx=[steam(2)], **A),
    frame(1, near="back", far="fwd", tail=-1, hy=1, arm="low", fx=[dust(10), steam(0)], **A),
    frame(0, near="tuck", far="mid", tail=1, fx=[steam(1)], **A),
    frame(-1, near="tuck", near_dx=2, far="back", tail=0, arm="rest", fx=[steam(2)], **A),
]
# Skip: hop off one foot, the other tucked; land, crouch, hop off the other.
skip = [
    frame(0, near="mid", far="tuck", tail=0, arm="rest", **P),
    frame(1, near="mid", far="tuck", tail=-1, hy=1, arm="low", **P),
    frame(-1, near="trail", far="tuck", far_dx=2, tail=1, arm="mid", **P),
    frame(-2, near="trail", far="tuck", far_dx=3, tail=1, arm="mid", fx=[sparkle(2, 6)], **P),
    frame(0, near="tuck", far="mid", far_dx=2, tail=0, arm="rest", **P),
    frame(1, near="tuck", far="mid", far_dx=2, tail=-1, hy=1, arm="low", **P),
    frame(-1, near="tuck", near_dx=1, far="trail", tail=1, arm="mid", **P),
    frame(-2, near="tuck", near_dx=2, far="trail", tail=1, arm="mid", fx=[twinkle(4, 7)], **P),
]
walk = stomp + skip
stand = frame()

# He leans back to make room under the jaw and swings the tiny arm from his chest up past his chin.
w_rest = frame(arm="rest", **P)
w_mid = frame(arm="mid", hx=-1, tail=1, **P)
w_out = frame(arm="out", hx=-1, hy=-1, tail=1, **P)
w_up = frame(arm="up", hx=-1, hy=-1, tail=0, **P)
wave = [w_rest, w_mid, w_out, w_up, w_up, w_out, w_up, w_up, w_out, w_up, w_mid, w_rest]

look_up = frame(head="up")
think = [look_up] * 3 + [frame(head="up", fx=[dots(1)])] * 3 + \
        [frame(head="up", fx=[dots(2)])] * 3 + [frame(head="up", fx=[dots(3)])] * 3

crouch = frame(1, hy=1, arm="low", tail=-1, **P)
celebrate = [
    frame(**P), crouch, crouch,
    frame(-1, near="trail", far="tuck", arm="out", hx=-1, tail=1, **P),
    frame(-2, near="tuck", far="tuck", far_dx=2, arm="up", hx=-1, tail=1, fx=[sparkle(3, 4)], **P),
    frame(-2, near="tuck", far="tuck", far_dx=2, arm="up", hx=-1, tail=0, fx=[sparkle(3, 3), twinkle(25, 11)], **P),
    frame(-1, near="mid", far="tuck", arm="out", hx=-1, tail=-1, fx=[twinkle(25, 10)], **P),
    frame(1, hy=1, arm="low", tail=1, fx=[dust(15)], **P),
    frame(0, arm="rest", tail=0, **P),
    frame(0, arm="out", hx=-1, hy=-1, **P), frame(0, arm="up", hx=-1, hy=-1, fx=[twinkle(26, 5)], **P), frame(0, arm="rest", **P),
]

# Mood: a tantrum (stomping in place, steaming), a pause, then he forgets and skips with a heart.
tantrum = [
    frame(0, near="tuck", far="mid", tail=1, arm="mid", fx=[steam(1)], **A),
    frame(1, near="mid", far="mid", tail=-1, hy=1, arm="low", fx=[dust(13), steam(0)], **A),
    frame(1, near="mid", far="mid", tail=0, hy=1, arm="low", fx=[steam(1)], **A),
    frame(0, near="mid", far="mid", tail=0, arm="rest", fx=[steam(2)], **A),
    frame(0, near="mid", far="tuck", far_dx=2, tail=1, arm="mid", fx=[steam(1)], **A),
    frame(1, near="mid", far="mid", far_dx=2, tail=-1, hy=1, arm="low", fx=[dust(10), steam(0)], **A),
    frame(1, near="mid", far="mid", far_dx=2, tail=0, hy=1, arm="low", fx=[steam(1)], **A),
    frame(0, near="mid", far="mid", tail=0, arm="rest", fx=[steam(2)], **A),
]
turn = [stand] * 4 + [frame(**P)] * 2
bounce = [frame(**{**kw, "fx": [heart(10, 3)] if i in (2, 3, 4) else kw.get("fx", [])})
          for i, kw in enumerate([
              dict(dy=0, near="mid", far="tuck", **P),
              dict(dy=1, near="mid", far="tuck", tail=-1, hy=1, arm="low", **P),
              dict(dy=-1, near="trail", far="tuck", far_dx=2, tail=1, arm="mid", **P),
              dict(dy=-2, near="trail", far="tuck", far_dx=3, tail=1, arm="mid", **P),
              dict(dy=0, near="tuck", far="mid", far_dx=2, **P),
              dict(dy=1, near="tuck", far="mid", far_dx=2, tail=-1, hy=1, arm="low", **P),
              dict(dy=-1, near="tuck", near_dx=1, far="trail", tail=1, arm="mid", **P),
              dict(dy=-2, near="tuck", near_dx=2, far="trail", tail=1, arm="mid", **P)])]
mood = tantrum * 2 + turn + bounce * 2 + [frame(**P)] * 4

ANIMATIONS = {"walk": walk, "stand": [stand], "wave": wave, "look-up": [look_up], "think": think,
              "celebrate": celebrate, "mood": mood}

# ---------------------------------------------------------------- rendering
def rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
COLORS = {k: rgb(v) for k, v in COL.items()}

def write_png(path, width, height, pixels):
    raw = b"".join(b"\0" + bytes(v for px in row for v in px) for row in pixels)
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))

class Canvas:
    def __init__(self, w, h, bg=(0, 0, 0, 0)):
        self.w, self.h, self.px = w, h, [[bg] * w for _ in range(h)]
    def rect(self, x, y, w, h, color):
        for yy in range(max(0, y), min(self.h, y + h)):
            for xx in range(max(0, x), min(self.w, x + w)):
                self.px[yy][xx] = color
    def sprite(self, grid, x, y, s):
        for gy, row in enumerate(grid):
            for gx, ch in enumerate(row):
                if ch != ".":
                    self.rect(x + gx * s, y + gy * s, s, s, COLORS[ch] + (255,))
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
    "E": ["###", "#..", "##.", "#..", "###"], "H": ["#.#", "#.#", "###", "#.#", "#.#"],
    "I": ["###", ".#.", ".#.", ".#.", "###"], "K": ["#.#", "#.#", "##.", "#.#", "#.#"],
    "L": ["#..", "#..", "#..", "#..", "###"], "N": ["#.#", "###", "###", "#.#", "#.#"],
    "O": [".#.", "#.#", "#.#", "#.#", ".#."], "P": ["##.", "#.#", "##.", "#..", "#.."],
    "R": ["##.", "#.#", "##.", "#.#", "#.#"], "S": [".##", "#..", ".#.", "..#", "##."],
    "T": ["###", ".#.", ".#.", ".#.", ".#."], "U": ["#.#", "#.#", "#.#", "#.#", "###"],
    "V": ["#.#", "#.#", "#.#", "#.#", ".#."], "W": ["#.#", "#.#", "###", "###", "#.#"],
    "X": ["...", "#.#", ".#.", "#.#", "..."], "Y": ["#.#", "#.#", ".#.", ".#.", ".#."],
    "M": ["#.#", "###", "###", "#.#", "#.#"], "0": ["###", "#.#", "#.#", "#.#", "###"],
    "1": [".#.", "##.", ".#.", ".#.", "###"], "2": ["##.", "..#", ".#.", "#..", "###"],
    "3": ["##.", "..#", ".#.", "..#", "##."], "4": ["#.#", "#.#", "###", "..#", "..#"],
    "5": ["###", "#..", "##.", "..#", "##."], "6": [".##", "#..", "###", "#.#", "###"],
    "7": ["###", "..#", ".#.", ".#.", ".#."], "8": ["###", "#.#", "###", "#.#", "###"],
    "9": ["###", "#.#", "###", "..#", "##."],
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
    rows = []
    for name, frames in ANIMATIONS.items():
        items = runs(frames)
        for k in range(0, len(items), 12):
            rows.append((name if k == 0 else "", items[k:k + 12]))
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
            one = Canvas(W, H)
            one.sprite(grid, 0, 0, 1)
            p = os.path.join(onex, f"{len(manifest['frames']):03d}.png")
            one.save(p)
            manifest["frames"].append(p)
        manifest["tags"].append({"name": name, "from": start, "to": len(manifest["frames"]) - 1})
    contact_sheet(os.path.join(OUT, "contact-sheet-light.png"), LIGHT, (40, 40, 44, 255))
    contact_sheet(os.path.join(OUT, "contact-sheet-dark.png"), DARK, (220, 220, 225, 255))
    actual_size(os.path.join(OUT, "actual-size-1x.png"), 1)
    actual_size(os.path.join(OUT, "actual-size-2x.png"), 2)
    with open(os.path.join(OUT, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print(f"{len(manifest['frames'])} frames:", ", ".join(f"{t['name']} {t['from']}-{t['to']}" for t in manifest["tags"]))
    if "--aseprite" in sys.argv:
        subprocess.run([ASEPRITE, "-b", "--script-param", f"manifest={os.path.join(OUT, 'manifest.json')}",
                        "--script-param", f"out={ASEPRITE_OUT}",
                        "--script", os.path.join(REDESIGN, "build-aseprite.lua")], check=True)

if __name__ == "__main__":
    main()
