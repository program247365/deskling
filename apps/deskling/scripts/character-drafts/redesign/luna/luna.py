"""Luna redesign draft: a sleepy little crescent moon in a nightcap.

    python3 -I luna.py              # writes out/1x/NNN.png, out/manifest.json, contact sheets
    python3 -I luna.py --aseprite   # also builds luna.aseprite next to this file

Stdlib only. Frames are composed from string-art parts (cap, pom, face, limbs) on a
shaded moon disc; stand.txt is the composed stand frame, written out for reference.
"""
import json, math, os, struct, subprocess, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
BUILD_LUA = os.path.join(HERE, "..", "build-aseprite.lua")
ASEPRITE = "/Applications/Aseprite.app/Contents/MacOS/aseprite"
W, H = 27, 18

PALETTE = {
    "H": "#f6f3dc",  # moon highlight, warm
    "L": "#d3e1f4",  # moon light (the body colour)
    "M": "#a3b9e2",  # moon mid, limbs, crater floors
    "D": "#6f84c0",  # moon core shadow, shifted to blue-violet
    "S": "#5b6797",  # moon shadow edge; the night side in phases
    "s": "#46507e",  # night side edge, mouth
    "c": "#9db0ec",  # nightcap light
    "n": "#7189d8",  # nightcap
    "N": "#5469b8",  # nightcap shadow
    "C": "#f1ead0",  # cap cuff
    "Y": "#f5d36e",  # star pom-pom and sparkles
    "p": "#eab3c8",  # blush
    "K": "#131414",  # eyes (menubar icon holes)
}

# ---------------------------------------------------------------- grid helpers
def blank():
    return [["."] * W for _ in range(H)]

def put(g, x, y, ch):
    if ch not in ". " and 0 <= x < W and 0 <= y < H:
        g[y][x] = ch

def stamp(g, rows, x0, y0):
    for dy, row in enumerate(rows):
        for dx, ch in enumerate(row):
            put(g, x0 + dx, y0 + dy, ch)

def freeze(g):
    return tuple("".join(r) for r in g)

# ---------------------------------------------------------------- the moon
CX, CY, R = 14.5, 8.5, 6.5  # stand disc: x 8..20, y 2..14, a true 13px circle
HOT = (0.10, -0.40)         # light hotspot, upper left of the crescent, in disc-normalised units
# The crescent: a second circle bites the back of the disc; the bitten part stays in shadow.
BITE = (-0.7, -0.05, 0.8)   # centre and radius, in disc-normalised units

def norm(x, y, cx, cy, rx, ry):
    return (x + .5 - cx) / rx, (y + .5 - cy) / ry

def full(x, y, cx, cy, rx, ry):
    nx, ny = norm(x, y, cx, cy, rx, ry)
    return nx * nx + ny * ny <= 1.0

def inside(x, y, cx, cy, rx, ry):
    """The lit crescent: the disc less the bite."""
    nx, ny = norm(x, y, cx, cy, rx, ry)
    bx, by, br = BITE
    return full(x, y, cx, cy, rx, ry) and (nx - bx) ** 2 + (ny - by) ** 2 > br * br

def tone(nx, ny):
    """Concentric bands round the hotspot: the shadow is a crescent hugging the lower right."""
    d = math.hypot(nx - HOT[0], ny - HOT[1])
    return "H" if d < 0.22 else "L" if d < 1.02 else "M" if d < 1.22 else "D" if d < 1.38 else "S"

def disc(g, cx, cy, rx, ry, shadow=None):
    """shadow(nx, ny) -> True puts that pixel on the night side."""
    for y in range(H):
        for x in range(W):
            if not inside(x, y, cx, cy, rx, ry):
                if full(x, y, cx, cy, rx, ry) and g[y][x] == ".":  # the unlit part, darker at its rim
                    rim = not all(full(x + i, y + j, cx, cy, rx, ry) for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                    g[y][x] = "s" if rim else "S"
                continue
            nx, ny = norm(x, y, cx, cy, rx, ry)
            ch = tone(nx, ny)
            if shadow:
                ch = ("s" if ch in "DS" else "S") if shadow(nx, ny) else ch.replace("H", "L")
            g[y][x] = ch

# craters: soft mid-tone dents on the lit crescent, away from the face
# Three craters, clear of the eyes: a big one over the eyes, a medium one low on the inner
# curve and a 1px pit near the top (under the cap when standing). Each is a D core with an M rim on its lit (upper-left) side.
# Offsets from the disc centre pixel; drawn after the shading so nothing paints over them.
CRATERS = [(1, -4, [".MM", "MDD"]), (0, 4, ["M.", "DD"]), (4, -6, ["D"])]

def craters(g, cx, cy, rx, ry):
    for ox, oy, art in CRATERS:
        for j, row in enumerate(art):
            for i, ch in enumerate(row):
                x, y = int(cx) + ox + i, int(cy) + oy + j
                if ch != "." and inside(x, y, cx, cy, rx, ry):
                    g[y][x] = ("s" if ch == "D" else "S") if g[y][x] in "Ss" else ch

# ---------------------------------------------------------------- face
def face(g, cx, cy, kind, night=False):
    ex, ey = int(cx) + 2, int(cy)  # back eye; front eye at +3, on the thick of the crescent
    lid = "s" if night else "M"
    if kind == "sleepy":       # heavy lids: a shade pixel over each eye
        for x in (ex, ex + 3):
            put(g, x, ey, "K"); put(g, x, ey - 1, lid)
        put(g, ex - 1, ey + 1, "p"); put(g, ex + 4, ey + 1, "p")
        put(g, ex + 1, ey + 2, "D"); put(g, ex + 2, ey + 2, "s")
    elif kind == "open":
        for x in (ex, ex + 3):
            put(g, x, ey, "K")
        put(g, ex - 1, ey + 1, "p"); put(g, ex + 4, ey + 1, "p")
        put(g, ex + 1, ey + 2, "s"); put(g, ex + 2, ey + 2, "s")
    elif kind == "up":         # eyes and mouth ride up and forward: the whole face tips back
        for x in (ex + 1, ex + 4):
            put(g, x, ey - 3, "K")
        put(g, ex, ey - 2, "p"); put(g, ex + 5, ey - 2, "p")
        put(g, ex + 3, ey - 1, "s")
    elif kind == "side":       # thinking: eyes up and to the front
        for x in (ex + 1, ex + 4):
            put(g, x, ey - 1, "K"); put(g, x - 1, ey - 1, "M")
        put(g, ex, ey + 1, "p"); put(g, ex + 4, ey + 1, "p")
        put(g, ex + 2, ey + 2, "s")
    elif kind == "happy":      # ^ ^ eyes, open smile
        for x in (ex - 1, ex + 3):
            put(g, x, ey, "K"); put(g, x + 1, ey - 1, "K"); put(g, x + 2, ey, "K")
        put(g, ex - 1, ey + 1, "p"); put(g, ex + 5, ey + 1, "p")
        put(g, ex + 1, ey + 2, "s"); put(g, ex + 2, ey + 2, "s")
    elif kind == "closed":     # asleep
        for x in (ex, ex + 3):
            put(g, x - 1, ey, "K"); put(g, x, ey, "K")
        put(g, ex - 1, ey + 1, "p"); put(g, ex + 4, ey + 1, "p")
        put(g, ex + 2, ey + 2, "s")

# ---------------------------------------------------------------- nightcap
# A small cap perched askew on the back of the head; its cuff follows the disc's
# upper-left curve, and the tail flops back to a star pom.
CAP = [
    "...............",   # y0 stays empty: the app's head-top test wants row 0 clear in stand and walk
    ".....cccccnnNC.",   # y1
    "....cnnNnnnnCC.",   # y2
    "...nN...nnCC...",   # y3
    "........NnC....",   # y4
]
POM = [".Y.", "YYY", ".Y."]
POM_X, POM_Y = 1, 3
CAP_DX = 3  # the cap sits on the top horn

def cap(g, dx, dy, pom_dx=0, pom_dy=0):
    dy = max(dy, 0)  # never off the top of the canvas: at the top of a jump the cap presses down
    stamp(g, POM, POM_X + CAP_DX + dx + pom_dx, POM_Y + dy + pom_dy)
    stamp(g, CAP, CAP_DX + dx, dy)

# ---------------------------------------------------------------- limbs
NEAR_HIP, FAR_HIP = 16, 13

def leg(g, hip_x, top, heel_x, foot_y, near, night=False):
    a, b = ("L", "M") if near else ("M", "D")
    if night:
        a, b = ("S", "s")
    for y in range(top, foot_y):
        t = (y - top + 1) / max(1, foot_y - top)  # the last shin row lands on the heel
        x = round(hip_x + (heel_x + 1 - hip_x) * t)
        put(g, x - 1, y, a); put(g, x, y, b)
    put(g, heel_x, foot_y, a); put(g, heel_x + 1, foot_y, b); put(g, heel_x + 2, foot_y, b)

ARMS = {  # (dx, dy) from the shoulder; d = outward. The last pixel is the lighter hand.
    "rest": [(0, 0), (0, 1), (0, 2)],
    "fwd":  [(0, 0), (0, 1), (1, 1), (1, 2)],
    "back": [(0, 0), (0, 1), (-1, 1), (-1, 2)],
    "out":  [(0, 0), (1, 0), (1, -1), (2, -1)],
    "up":   [(0, 0), (0, -1), (1, -1), (1, -2), (1, -3)],
    "high": [(0, 0), (0, -1), (1, -1), (1, -2), (1, -3), (1, -4), (1, -5)],
    "tip":  [(0, 0), (0, -1), (1, -1), (1, -2), (2, -2), (2, -3), (3, -3)],
    "chin": [(0, 0), (0, 1), (1, 0), (1, -1), (1, -2), (0, -2)],
}

def arm(g, sx, sy, pose, front, night=False):
    """sx, sy: shoulder pixel just outside the disc. Front arm points right, back arm left."""
    d = 1 if front else -1
    pts = ARMS[pose]
    body, hand = ("S", "S") if night else ("M", "L")
    raised = pose in ("up", "high", "tip")
    for i, (ox, oy) in enumerate(pts):
        last = i == len(pts) - 1
        put(g, sx + d * ox, sy + oy, hand if last else body)
        if raised and not last:  # raised arms are 2px thick, so they hold up at 1x
            put(g, sx + d * (ox + 1), sy + oy, body)
    put(g, sx - d, sy, body)  # root overlaps the rim so the arm is 2px where it joins

# ---------------------------------------------------------------- effects
def sparkle(g, x, y):
    put(g, x, y - 1, "Y"); put(g, x - 1, y, "Y"); put(g, x, y, "Y"); put(g, x + 1, y, "Y"); put(g, x, y + 1, "Y")

def twinkle(g, x, y):
    put(g, x, y, "Y")

ZED = ["cccc", "..c.", ".c..", "cccc"]

# ---------------------------------------------------------------- compose
def luna(dx=0, dy=0, rx=R, ry=R, face_kind="sleepy", near=None, far=None,
         arms=("rest", "rest"), pom=(0, 0), shadow=None, night=False, extras=()):
    """near/far: (heel_x, foot_y) or None for standing feet. arms: (back, front)."""
    g = blank()
    cx, cy = CX + dx, CY + dy + (R - ry)  # squash and stretch keep the bottom row
    bottom = int(cy + ry) - 1
    near = near or (NEAR_HIP - 1, 17)
    far = far or (FAR_HIP - 3, 17)
    far_hip = far[2] if len(far) > 2 else FAR_HIP
    near_hip = near[2] if len(near) > 2 else NEAR_HIP
    leg(g, far_hip + dx, bottom, far[0], far[1], False, night)
    leg(g, near_hip + dx, bottom, near[0], near[1], True, night)
    back_y = int(cy) + 1  # the back arm comes out of the hollow of the crescent
    back_x = next(x for x in range(W) if inside(x, back_y, cx, cy, rx, ry)) - 1
    arm(g, back_x, back_y, arms[0], False, night)
    disc(g, cx, cy, rx, ry, shadow)
    craters(g, cx, cy, rx, ry)
    lift = R - ry
    cap(g, dx, dy + (math.ceil(lift) if lift > 0 else math.floor(lift)), *pom)
    face(g, cx, cy, face_kind, night)
    arm(g, int(cx + rx), int(cy) + 1, arms[1], True, night)
    for fx in extras:
        fx(g)
    return freeze(g)

STAND = luna()

# ---------------------------------------------------------------- sequencing
def seq(*keys, loop=True):
    """keys: dicts of luna() kwargs. Fills in the pom so it answers the body a frame late."""
    frames = []
    for i, k in enumerate(keys):
        k = dict(k)
        prev = keys[i - 1] if (i or loop) else k
        lag = max(-1, min(1, prev.get("dy", 0) - k.get("dy", 0)))
        k.setdefault("pom", (prev.get("dx", 0) - k.get("dx", 0), lag))
        frames.append(luna(**k))
    return frames

def hold(k, n):
    return [k] * n

SQUASH = dict(rx=7.0, ry=6.0)
STRETCH = dict(rx=6.0, ry=7.0)

# ---------------------------------------------------------------- walk
# One leg's 8 frames from its forward contact: (heel offset from the hip, foot row).
# The planted foot slides back ~1.5px a frame; the swing foot lifts, tucks under the hip and reaches.
# Heel x is absolute, the same for both legs, so the two steps mirror: wide contact x8..20 each time.
STEP = [(18, 17), (16, 17), (14, 17), (11, 17), (8, 17), (7, 17), (12, 16), (16, 16)]
# Hip x per phase: the supporting leg sits under the front of the body, the swinging one
# under the back, so the two steps mirror and the legs never fuse when they pass.
HIP = [16, 16, 16, 14, 13, 13, 13, 15]
BOB = [0, 1, 0, -1] * 2               # contact, down (lowest), pass, up (highest): 1px per tick
SWING = ["back", "back", "rest", "fwd", "fwd", "fwd", "rest", "back"]  # front arm; back arm opposes
OPP = {"back": "fwd", "fwd": "back", "rest": "rest"}

def walk():
    keys = []
    for i in range(8):
        n, f = STEP[i] + (HIP[i],), STEP[(i + 4) % 8] + (HIP[(i + 4) % 8],)
        keys.append(dict(dy=BOB[i], face_kind="open",
                         near=n, far=f,
                         arms=(OPP[SWING[i]], SWING[i])))
    return seq(*keys)

# ---------------------------------------------------------------- acts
def wave():
    a = dict(face_kind="happy", arms=("rest", "high"))
    b = dict(face_kind="happy", arms=("rest", "tip"))
    up = dict(face_kind="open", arms=("rest", "up"))
    return seq(up, *hold(a, 2), *hold(b, 2), *hold(a, 2), *hold(b, 2), *hold(a, 2), up)

def look_up():
    # face rides up the disc, the body stretches and leans back a pixel, the pom swings down
    return seq(dict(face_kind="up", dx=-1, **STRETCH, arms=("back", "out"), pom=(0, 1)))

def think():
    base = dict(face_kind="side", arms=("rest", "chin"))
    dot = lambda n: lambda g: [put(g, 20 + 2 * i, 2 - i, "n") for i in range(n)]
    return seq(*hold(base, 3), *hold(dict(base, extras=(dot(1),)), 4), *hold(dict(base, extras=(dot(2),)), 4),
               *hold(dict(base, extras=(dot(3),)), 5), dict(base, dy=1), dict(face_kind="open"))

def celebrate():
    stars = lambda *pts: tuple((lambda x, y: lambda g: sparkle(g, x, y))(x, y) for x, y in pts)
    happy = dict(face_kind="happy")
    crouch = dict(happy, **SQUASH, arms=("back", "back"), near=(NEAR_HIP, 17), far=(FAR_HIP - 4, 17))
    rise = dict(happy, **STRETCH, dy=-1, arms=("up", "up"), near=(NEAR_HIP, 16), far=(FAR_HIP - 3, 16))
    peak = dict(happy, dy=-1, arms=("high", "high"), near=(NEAR_HIP + 1, 15), far=(FAR_HIP - 4, 15))
    land = dict(happy, **SQUASH, arms=("out", "out"), near=(NEAR_HIP, 17), far=(FAR_HIP - 4, 17))
    return seq(dict(face_kind="open"), crouch, crouch, rise,
               dict(peak, extras=stars((24, 3))), dict(peak, extras=stars((24, 3), (3, 12))),
               dict(peak, extras=stars((25, 2), (3, 12))), dict(rise, extras=stars((3, 13))),
               land, land, dict(happy, arms=("up", "up"), extras=stars((24, 5))),
               *hold(dict(happy, arms=("up", "up")), 3), dict(happy, dy=1), happy, loop=False)

def phases():
    # Curved terminator: the night edge is a half-ellipse, so the lit part goes
    # gibbous -> half -> crescent -> new, then back.
    term = lambda k, ny: k * math.sqrt(max(0.0, 1 - ny * ny))
    waning = lambda k: lambda nx, ny: nx > term(k, ny)   # night grows from the right
    waxing = lambda k: lambda nx, ny: nx < term(k, ny)   # light returns from the right
    new = lambda nx, ny: True
    zed = lambda x, y: lambda g: stamp(g, ZED, x, y)
    sleepy, closed = dict(face_kind="sleepy"), dict(face_kind="closed")
    asleep = dict(closed, shadow=new, night=True)
    keys = hold(sleepy, 3)
    for k in (0.75, 0.3, -0.3, -0.75):
        keys += hold(dict(sleepy, shadow=waning(k)), 2)
    keys += hold(dict(asleep, dy=1), 2)
    for x, y in ((21, 3), (22, 2), (23, 1), (23, 0)):  # one Z drifting up
        keys += hold(dict(asleep, dy=1, extras=(zed(x, y),)), 2)
    keys += hold(asleep, 1)
    for k in (0.75, 0.3, -0.3, -0.75):
        keys += hold(dict(sleepy if k > 0 else dict(face_kind="open"), shadow=waxing(k)), 2)
    keys += [dict(face_kind="open", extras=(lambda g: twinkle(g, 22, 3),)),
             dict(face_kind="open", extras=(lambda g: sparkle(g, 22, 3),)),
             dict(face_kind="open", extras=(lambda g: twinkle(g, 22, 3),)), sleepy]
    return seq(*keys, loop=False)

def ready():
    fists = dict(face_kind="open", arms=("up", "up"))
    crouch = dict(fists, **SQUASH)
    hop = dict(fists, **STRETCH, dy=-1, near=(NEAR_HIP, 16), far=(FAR_HIP - 3, 16))
    return seq(crouch, dict(hop, dx=1), dict(crouch, dx=1), dict(fists, dx=1),
               dict(crouch, dx=1), hop, crouch, fists)

ANIMATIONS = {
    "walk": walk(),
    "stand": [STAND],
    "wave": wave(),
    "look-up": look_up(),
    "think": think(),
    "celebrate": celebrate(),
    "phases": phases(),
    "ready": ready(),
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

def check():
    for name, frames in ANIMATIONS.items():
        for i, g in enumerate(frames):
            assert len(g) == H and all(len(r) == W for r in g), (name, i)
            if name in ("walk", "stand", "wave", "look-up", "think"):
                assert any(ch != "." for ch in g[17]), f"{name} {i}: nothing on the ground row"
    eyes = sum(r.count("K") for r in STAND)
    assert eyes == 2, f"stand frame must have exactly 2 eye pixels, has {eyes}"

def main():
    check()
    onex = os.path.join(OUT, "1x")
    os.makedirs(onex, exist_ok=True)
    for f in os.listdir(onex):
        if f.endswith(".png"):
            os.remove(os.path.join(onex, f))
    manifest = {"tags": [], "frames": []}
    for name, frames in ANIMATIONS.items():
        start = len(manifest["frames"])
        for grid in frames:
            one = Canvas(W, H)
            one.sprite(grid, 0, 0, 1)
            p = os.path.join(onex, f"{len(manifest['frames']):03d}.png")
            one.save(p)
            manifest["frames"].append(p)
        manifest["tags"].append({"name": name, "from": start, "to": len(manifest["frames"]) - 1})
    with open(os.path.join(HERE, "stand.txt"), "w") as f:
        f.write("\n".join(STAND) + "\n")
    contact_sheet(os.path.join(OUT, "contact-sheet-light.png"), LIGHT, (40, 40, 44, 255))
    contact_sheet(os.path.join(OUT, "contact-sheet-dark.png"), DARK, (220, 220, 225, 255))
    actual_size(os.path.join(OUT, "actual-size-1x.png"), 1)
    actual_size(os.path.join(OUT, "actual-size-2x.png"), 2)
    with open(os.path.join(OUT, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print(f"{len(manifest['frames'])} frames in {len(manifest['tags'])} tags -> {OUT}")
    print([(t["name"], t["from"], t["to"]) for t in manifest["tags"]])
    if "--aseprite" in sys.argv:
        target = os.path.join(HERE, "luna.aseprite")
        subprocess.run([ASEPRITE, "-b", "--script-param", f"manifest={os.path.join(OUT, 'manifest.json')}",
                        "--script-param", f"out={target}", "--script", BUILD_LUA], check=True)

if __name__ == "__main__":
    main()
