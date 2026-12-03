"""Octo redesign draft: a purple octopus whose arms do the acting.

The mantle is string art. Each ground arm is a small hand-drawn stamp with four
poses (plant, rise, lift, fall); a walk runs the poses down the arms front to
back, so the tips ripple in sequence while the mantle bobs a frame behind.
Raised arms (wave, think, celebrate) are drawn as tubes from a sway curve with
a curled tip.

  python3 -I octo.py              # out/1x/NNN.png, out/manifest.json, contact sheets
  python3 -I octo.py --aseprite   # also builds octo.aseprite with batch Aseprite
"""
import json, math, os, struct, subprocess, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
BUILD_LUA = os.path.join(os.path.dirname(HERE), "build-aseprite.lua")
ASEPRITE = "/Applications/Aseprite.app/Contents/MacOS/aseprite"
W, H, GROUND = 27, 18, 17

COL = {
    "X": "#3b2a6e",  # deep shadow: mouth (blue-shifted)
    "D": "#6346a8",  # shadow: undersides, right flank, spots, far arm
    "M": "#9a72cf",  # mid: the original Octo purple; body and arms
    "L": "#bf94e0",  # light: lit top-left of the dome
    "H": "#efc6e6",  # highlight: warm pink-white sheen
    "p": "#e88fb4",  # accent: suckers in curled tips, tongue, blush
    "K": "#131414",  # eyes (menubar icon holes)
    "y": "#f8d45a",  # sparkle (celebrate)
    "s": "#b7d3ee",  # thought dots (the original Octo's)
}

# The mantle, facing right: a dome leaning back, eyes low on the front, a
# webbed skirt on the last row where the arms join.
MANTLE = [
    ".....LLLLL......",
    "...LLHHLLLMM....",
    "..LLHLLMMMMMM...",
    "..LHLMMMMMMMMD..",
    ".LLLMMMDMMMMMMD.",
    ".LLMMMMMMMMMMMD.",
    ".MMMDMMMMMMMMMD.",
    ".MMMMMMMMMKMMKD.",
    ".DMMMMDMMMMMMMD.",
    ".DDMMMMMMMMXXMD.",
    "..DDMMMMMMMMMDD.",
    "MMMDDDMMMMMDDMMM",
]
MX, MY = 5, 2    # mantle top-left in the stand pose; its web sits on row 13

# Ground arms, bottom row on the ground. name, pose, x of the left column.
ARM_ART = """
far plant 10
.D.
.DD
far rise 10
.D.
.DD
far lift 10
.DD
...
far fall 10
.D.
.D.
mf plant 13
MMD...
.MMD..
..MMD.
...MMp
mf rise 13
MMD...
.MMD..
..MMDp
....M.
mf lift 13
MMD...
.MMDMM
...Mp.
......
mf fall 13
MMD....
.MMD...
..MMDM.
....Mp.
F plant 17
DDMMM...
..DDMMM.
....DMpM
.....MMM
F rise 17
DDMMM....
..DDMMMM.
.....DMpM
.......M.
F lift 17
......MM.
DDMMMM..M
..DDMMpMM
.........
.........
F fall 17
DDMMM....
..DDMMMM.
......DMM
........p
"""


def parse_arms(text):
    arms, cur = {}, None
    for line in text.strip().splitlines():
        parts = line.split()
        if len(parts) == 3:
            cur = []
            arms.setdefault(parts[0], {})[parts[1]] = (int(parts[2]), cur)
        else:
            cur.append(line)
    return arms


ARMS = parse_arms(ARM_ART)


def mirrored(arm, x_right):
    """The back arms are the front ones flipped, with their right column at x_right."""
    return {pose: (x_right - len(art[0]) + 1, [r[::-1] for r in art]) for pose, (x, art) in arm.items()}


ARMS["B"] = mirrored(ARMS["F"], 8)
ARMS["mb"] = mirrored(ARMS["mf"], 11)
ARM_ORDER = ["far", "B", "mb", "mf", "F"]   # draw order, back to front


def blank():
    return [["."] * W for _ in range(H)]


def put(g, x, y, c):
    if 0 <= x < W and 0 <= y < H:
        g[y][x] = c


def get(g, x, y):
    return g[y][x] if 0 <= x < W and 0 <= y < H else None


def stamp(g, art, x0, y0):
    for j, row in enumerate(art):
        for i, c in enumerate(row):
            if c != ".":
                put(g, x0 + i, y0 + j, c)


def mantle(face="calm", squash=0, lean=0):
    """Mantle rows with a face. squash>0 flattens by n rows and widens the
    lower half; squash<0 stretches. lean shifts the dome's top back (<0)."""
    rows = list(MANTLE)
    if squash > 0:
        for _ in range(squash):
            del rows[5]

        def bulge(r):   # one pixel wider each side, copying the edge colour
            a, b = len(r) - len(r.lstrip(".")), len(r.rstrip("."))
            r = list(r)
            if a > 0:
                r[a - 1] = r[a]
            if b < len(r):
                r[b] = r[b - 1]
            return "".join(r)
        n = len(rows)
        rows = [bulge(r) if n - 1 - squash - 2 <= i < n - 1 else r for i, r in enumerate(rows)]
    elif squash < 0:
        for _ in range(-squash):
            rows.insert(5, rows[5])
    if lean:
        k = abs(lean)
        rows = [(r[k:] + "." * k if lean < 0 else "." * k + r[:-k]) if i < 4 else r
                for i, r in enumerate(rows)]
    rows = [list(r) for r in rows]
    ey = next(i for i, r in enumerate(rows) if "K" in r)
    eyes = [i for i, c in enumerate(rows[ey]) if c == "K"]
    for x in eyes:
        rows[ey][x] = "M"
    my = ey + 2
    mouth = [i for i, c in enumerate(rows[my]) if c == "X"]

    def setc(x, y, c):
        if 0 <= y < len(rows) and 0 <= x < len(rows[y]):
            rows[y][x] = c

    if face == "calm":
        for x in eyes:
            setc(x, ey, "K")
    elif face == "up":          # the whole face turned up the dome, mouth a small o
        for x in eyes:
            setc(x, ey - 2, "K")
        for x in mouth:
            setc(x, my, "M")
        setc(mouth[1], my - 1, "X")
    elif face == "happy":       # arched eyes, open grin, blush
        for x in (eyes[0] - 1, eyes[1]):    # spread a pixel so the arcs don't touch
            setc(x, ey - 1, "K")
            setc(x - 1, ey, "K")
            setc(x + 1, ey, "K")
        for x in mouth:
            setc(x, my, "K")
        setc(mouth[0], my + 1, "p")
        setc(eyes[0] - 3, ey + 1, "p")
    elif face == "grin":        # eyes open, open mouth with tongue
        for x in eyes:
            setc(x, ey, "K")
        for x in mouth:
            setc(x, my, "K")
        setc(mouth[0], my + 1, "p")
    elif face == "squint":      # effort: eyes squeezed
        for x in eyes:
            setc(x - 1, ey, "K")
            setc(x, ey, "K")
    elif face == "blink":
        for x in eyes:
            setc(x, ey, "D")
    return ["".join(r) for r in rows]


def raised_arm(root, height, sway=0, tip=0, curl=1, thick=0.75):
    """An arm raised from root (x, y) up `height` rows, as (x, y, colour)
    cells. sway bows the middle sideways and tip moves the end further, so
    the end can lag the middle. curl +1 curls the tip forward, -1 back."""
    rx, ry = root
    xs = [rx + round(sway * math.sin(math.pi * k / height * 0.9) + tip * (k / height) ** 2)
          for k in range(height + 1)]
    cells = []
    for k, x in enumerate(xs):
        y = ry - k
        cells.append((x, y, "M"))
        prev = xs[k - 1] if k else x
        for gx in range(min(prev, x) + 1, max(prev, x)):   # keep a steep lean connected
            cells.append((gx, y, "M"))
        if k / height < thick:
            nxt = xs[min(k + 1, height)] - x
            back = -1 if (nxt > 0 or (nxt == 0 and curl > 0)) else 1
            cells.append((x + back, y, "M" if back < 0 else "D"))
    tx, ty, c = xs[-1], ry - height, curl
    cells += [(tx, ty - 1, "M"), (tx + c, ty - 2, "M"), (tx + 2 * c, ty - 2, "M"),
              (tx + 3 * c, ty - 1, "M"), (tx + 3 * c, ty, "M"), (tx + 2 * c, ty - 1, "p")]
    return cells


def octo(face="calm", dy=0, squash=0, lean=0, poses=None, shift=None, hide=(), raised=(), fx=(), dx=0, lift=0):
    """One frame. poses: arm -> pose name (default plant). shift: arm -> x
    offset. hide: ground arms left out (replaced by raised ones). raised:
    cell lists from raised_arm. dy moves the mantle; ground arms stay planted
    and stretch up to it, unless lift moves the whole octopus off the ground."""
    poses, shift = poses or {}, shift or {}
    m = mantle(face, squash, lean)
    top = MY + dy - lift + (len(MANTLE) - len(m))
    web = top + len(m) - 1
    g = blank()
    for name in ARM_ORDER:
        if name in hide:
            continue
        x0, art = ARMS[name][poses.get(name, "plant")]
        x0 += shift.get(name, 0) + dx
        y0 = GROUND - len(art) + 1 - lift
        firstrow = next((j for j, r in enumerate(art) if r.strip(".")), 0)
        for y in range(web + 1, y0 + firstrow):   # stretch up to a raised mantle
            stamp(g, [art[firstrow]], x0, y)
        stamp(g, art, x0, y0)
    stamp(g, m, MX + dx, top)
    for arm in raised:
        for x, y, c in arm:
            put(g, x + dx, y, c)
    for f in fx:
        f(g)
    return ["".join(r) for r in g]


def sparkle(x, y):
    return lambda g: [put(g, x + a, y + b, "y") for a, b in ((1, 0), (0, 1), (1, 1), (2, 1), (1, 2))]


def twinkle(x, y):
    return lambda g: put(g, x, y, "y")


def dot(x, y, c="s"):
    return lambda g: put(g, x, y, c)


# ---------------------------------------------------------------- animations

STAND = octo()

# Walk: each arm runs plant x4, rise, lift, lift, fall; the front arm leads
# and each arm behind starts two frames later, so a lift ripples back along
# the body. The mantle rises while an arm is up and sinks as it plants.
CYCLE = ["plant", "plant", "plant", "plant", "rise", "lift", "lift", "fall"]
REACH = {"plant": 0, "rise": 0, "lift": 1, "fall": 1}   # lifted arms swing forward
WALK_ORDER = ["F", "mf", "mb", "B"]


def walk_frame(f):
    poses, shift = {}, {}
    for k, name in enumerate(WALK_ORDER):
        pose = CYCLE[(f + 4 - 2 * k) % 8]
        poses[name] = pose
        shift[name] = REACH[pose]
    poses["far"] = CYCLE[(f + 4 - 5) % 8]
    stretch = [1, 0, -1, -1, 1, 0, -1, -1][f] if WALK_SQUASH else [0, -1, -1, 0, 0, -1, -1, 0][f]
    return octo(squash=stretch, poses=poses, shift=shift)


WALK_SQUASH = True


WALK = [walk_frame(f) for f in range(8)]


# Wave: the front arm peels off the ground, rises well above the dome and
# waves; the curled tip lags the middle of the arm by a frame, overshoots,
# and settles as the arm comes back down.
FRONT_ROOT, BACK_ROOT = (21, 13), (5, 13)


def front_up(height, sway=0, tip=0, curl=1, lift=0):
    return raised_arm((FRONT_ROOT[0], FRONT_ROOT[1] - lift), height, sway, tip, curl)


def back_up(height, sway=0, tip=0, curl=-1, lift=0):
    return raised_arm((BACK_ROOT[0] - 1, BACK_ROOT[1] - lift), height, sway, tip, curl)


def waving(height, sway, tip, face="grin", **kw):
    return octo(face=face, hide=("F",), raised=[front_up(height, sway, tip)], **kw)


WAVE = [
    octo(poses={"F": "rise"}),
    octo(poses={"F": "lift"}, squash=1),                  # anticipation: dips
    waving(6, 2, 1, squash=-1),
    waving(10, 2, -1, squash=-1),                         # shoots up, tip trailing
    waving(10, 1, 1),
    waving(10, 0, 3),                                     # middle swings back...
    waving(10, 0, 2),                                     # ...the tip follows over
    waving(10, 1, 0),
    waving(10, 2, -1),
    waving(10, 1, 1),
    waving(10, 0, 3),
    waving(10, 0, 2),
    waving(10, 1, 0),
    waving(8, 2, 0, face="calm"),
    waving(5, 2, 1, face="calm"),
    octo(poses={"F": "fall"}),
    octo(),
]

# Look-up: the dome tips back, it rises a pixel and the eyes roll up.
LOOK_UP = [octo(face="up", squash=-1, poses={"F": "rise", "mf": "rise"})]

# Think: eyes up, one arm curled at the chin tapping, a back arm drumming the
# ground, thought dots rising one by one.
CHIN = [   # the front arm bent up like a question mark, tip at the chin; x from 18, y from 9
    ["...MM..",
     "..M.pMD",
     ".M...MM",
     ".....MM",
     "...DMM."],
    ["..MM...",   # tap: the tip lifts off the chin
     ".M.pMD.",
     ".M..MM.",
     ".....MM",
     "...DMM."],
]


def thinking(f):
    tap = (f // 3) % 2 if f % 12 < 6 else 0
    dots = [dot(21, 2), dot(23, 1), dot(25, 0)][: min(3, f // 6)]
    chin = [(18 + i, 9 + j, c) for j, r in enumerate(CHIN[tap]) for i, c in enumerate(r) if c != "."]
    return octo(face="up", squash=-1, hide=("F",), raised=[chin], fx=dots,
                poses={"B": ["plant", "rise"][(f // 2) % 2]})


THINK = [thinking(f) for f in range(24)]

# Celebrate: crouch, spring up with every arm off the ground, fling the two
# outer arms up and wide at the top, float them down a frame late, squash on
# landing, then a smaller second hop.
def jump(lift, up=None, face="happy", fx=(), squash=0, poses="lift"):
    raised = []
    hide = ()
    if up:
        h, s, t = up
        raised = [front_up(h, s, t, lift=lift), back_up(h, -s, -t, lift=lift)]
        hide = ("F", "B")
    return octo(face=face, lift=lift, squash=squash, hide=hide, raised=raised, fx=fx,
                poses={n: poses for n in ("B", "mb", "mf", "F", "far")})


SPREAD = {"B": -1, "F": 1}
CELEBRATE = [
    octo(face="happy"),
    octo(face="squint", squash=1, shift=SPREAD),                      # crouch
    octo(face="squint", squash=2, shift={"B": -2, "F": 2, "mb": -1, "mf": 1}),
    jump(1, face="happy", squash=-1, poses="fall"),                   # launch: arms trail
    jump(2, up=(5, 2, 2)),                                            # arms fling up
    jump(2, up=(7, 2, 3), fx=[twinkle(25, 1), twinkle(0, 2)]),        # apex
    jump(2, up=(7, 3, 2), fx=[twinkle(26, 0), twinkle(1, 0)]),
    jump(1, up=(8, 2, 3), poses="fall"),                              # falling: arms float
    octo(face="happy", squash=2, shift={"B": -2, "F": 2, "mb": -1, "mf": 1}),  # land
    octo(face="happy", squash=1, shift=SPREAD),
    octo(face="happy", fx=[sparkle(21, 0)]),
    octo(face="happy", squash=1, shift=SPREAD),
    jump(1, up=(6, 2, 2)),                                            # small hop
    jump(1, up=(7, 2, 3)),
    octo(face="happy", squash=1, shift=SPREAD),
    octo(face="happy"),
]

ANIM = [("walk", WALK), ("stand", [STAND]), ("wave", WAVE), ("look-up", LOOK_UP),
        ("think", THINK), ("celebrate", CELEBRATE)]


# ---------------------------------------------------------------- output

def write_png(path, w, h, px):
    raw = b"".join(b"\0" + b"".join(bytes(p) for p in px[y * w:(y + 1) * w]) for y in range(h))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                 + ch(b"IDAT", zlib.compress(raw, 9)) + ch(b"IEND", b""))


def rgba(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) + (255,)


def frame_png(path, g):
    write_png(path, W, H, [rgba(COL[c]) if c != "." else (0, 0, 0, 0) for r in g for c in r])


def contact_sheet(path, rows, scale, bg):
    """rows: one list of frames per tag, laid out one tag per row."""
    pad = 2
    cols = max(len(r) for r in rows)
    sw, sh = cols * (W + pad) + pad, len(rows) * (H + pad) + pad
    px = [rgba(bg)] * (sw * scale * sh * scale)
    tick = rgba("#808088")
    for j, frames in enumerate(rows):
        for i, g in enumerate(frames):
            ox, oy = pad + i * (W + pad), pad + j * (H + pad)
            for y in range(H):
                for x in range(W):
                    c = g[y][x]
                    if c == ".":
                        continue
                    col = rgba(COL[c])
                    for yy in range(scale):
                        base = ((oy + y) * scale + yy) * sw * scale + (ox + x) * scale
                        px[base:base + scale] = [col] * scale
            base = (oy + H) * scale * sw * scale + ox * scale
            px[base:base + W * scale] = [tick] * (W * scale)
    write_png(path, sw * scale, sh * scale, px)


def main():
    frames_dir = os.path.join(OUT, "1x")
    os.makedirs(frames_dir, exist_ok=True)
    for f in os.listdir(frames_dir):
        os.remove(os.path.join(frames_dir, f))
    tags, paths = [], []
    for name, frames in ANIM:
        tags.append({"name": name, "from": len(paths), "to": len(paths) + len(frames) - 1})
        for g in frames:
            assert len(g) == H and all(len(r) == W for r in g), name
            path = os.path.join(frames_dir, f"{len(paths):03d}.png")
            frame_png(path, g)
            paths.append(path)
    # the menubar icon punches out the stand frame's eye-coloured pixels: only the eyes
    assert sum(r.count("K") for r in STAND) == 2, "stand frame must use K for the two eyes only"
    assert "K" in "".join(LOOK_UP[0][:9]), "look-up frame 0 must have its eyes up"
    manifest = os.path.join(OUT, "manifest.json")
    with open(manifest, "w") as fh:
        json.dump({"tags": tags, "frames": paths}, fh, indent=1)
    rows = [frames for _, frames in ANIM]
    contact_sheet(os.path.join(OUT, "sheet-light.png"), rows, 6, "#ececee")
    contact_sheet(os.path.join(OUT, "sheet-dark.png"), rows, 6, "#1e1f22")
    contact_sheet(os.path.join(OUT, "stand-1x-2x.png"), [[STAND, WALK[2], WAVE[5], CELEBRATE[5]]], 2, "#ececee")
    print(f"{len(paths)} frames:", ", ".join(f"{t['name']} {t['from']}-{t['to']}" for t in tags))
    if "--aseprite" in sys.argv:
        out = os.path.join(HERE, "octo.aseprite")
        subprocess.run([ASEPRITE, "-b", "--script-param", f"manifest={manifest}",
                        "--script-param", f"out={out}", "--script", BUILD_LUA], check=True)


if __name__ == "__main__":
    main()
