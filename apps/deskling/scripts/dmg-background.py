#!/usr/bin/env python3
"""Draws the disk image window's background: a soft gradient of sky, sage, sand and terracotta, two frosted
panels (the app on the left, the Applications link on the right), a pixel arrow between them, and
the cast standing along the bottom.

    uv run --with pillow scripts/dmg-background.py      (from apps/deskling)

Writes Resources/dmg/background.png and background@2x.png, which are committed, so a release never
needs this script. scripts/release.sh places the icons to match the LAYOUT numbers below; change
them in both places together.
"""
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
CAST = os.path.join(APP, "..", "website", "assets", "characters")
OUT = os.path.join(APP, "Resources", "dmg")

# LAYOUT, in points. Keep in step with scripts/release.sh.
WIDTH, HEIGHT = 660, 400
ICON_Y = 170           # centre of both icons
APP_X, APPS_X = 168, 492

CREAM = (250, 249, 245)
WHITE = (255, 255, 255)
CLAWD = (217, 119, 87)

# Where each glow sits and its colour: a cream desk under a pale sky, with sage, sand, and a little
# of Clawd's terracotta warming the corner the app is dragged to.
GLOWS = [
    ((0.05, 0.00), 380, (140, 190, 228)),  # sky, top left
    ((0.10, 1.00), 360, (140, 186, 132)),  # sage, bottom left
    ((0.55, 0.45), 260, (246, 236, 214)),  # cream, middle
    ((0.95, 0.00), 320, (236, 196, 128)),  # sand, top right
    ((1.00, 1.05), 360, (214, 120, 84)),   # terracotta, bottom right
]

PANEL_INSET, PANEL_GAP, PANEL_RADIUS = 10, 10, 16

# The cast along the bottom, left to right, as the site's standing frames.
LINEUP = ["octo", "minx", "tiff", "clawd", "luna", "sol", "polarbear"]
CAST_CELL = 3          # points per art pixel; the frames are drawn at 8 pixels per art pixel


def gradient(scale):
    img = Image.new("RGB", (WIDTH * scale, HEIGHT * scale), CREAM)
    for (fx, fy), radius, colour in GLOWS:
        mask = Image.new("L", img.size, 0)
        d = ImageDraw.Draw(mask)
        cx, cy, r = fx * WIDTH * scale, fy * HEIGHT * scale, radius * scale * 0.55
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=230)
        mask = mask.filter(ImageFilter.GaussianBlur(radius * scale * 0.45))
        img.paste(colour, (0, 0), mask)
    return img


def rounded(size, box, radius, fill=255):
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius, fill=fill)
    return mask


def panels(img, scale):
    """Two frosted panels: a white wash with a brighter rim, like glass over the gradient."""
    half = WIDTH // 2
    boxes = [
        (PANEL_INSET, PANEL_INSET, half - PANEL_GAP // 2, HEIGHT - PANEL_INSET),
        (half + PANEL_GAP // 2, PANEL_INSET, WIDTH - PANEL_INSET, HEIGHT - PANEL_INSET),
    ]
    for box in boxes:
        box = [v * scale for v in box]
        r = PANEL_RADIUS * scale
        img.paste(WHITE, (0, 0), rounded(img.size, box, r, fill=72))
        rim = ImageChops.subtract(rounded(img.size, box, r),
                                  rounded(img.size, [box[0] + scale, box[1] + scale,
                                                     box[2] - scale, box[3] - scale], r - scale))
        img.paste(WHITE, (0, 0), rim.point(lambda v: v * 150 // 255))


ARROW = [
    ".......#.....",
    ".......##....",
    ".......###...",
    "############.",
    "############.",
    ".......###...",
    ".......##....",
    ".......#.....",
]
ARROW_CELL = 5         # points per square of the arrow


def arrow(scale):
    """The arrow's mask, drawn square by square from ARROW, centred between the panels."""
    mask = Image.new("L", (WIDTH * scale, HEIGHT * scale), 0)
    d = ImageDraw.Draw(mask)
    cell = ARROW_CELL * scale
    left = (WIDTH * scale - len(ARROW[0]) * cell) // 2
    top = ICON_Y * scale - len(ARROW) * cell // 2
    for row, line in enumerate(ARROW):
        for col, square in enumerate(line):
            if square == "#":
                x, y = left + col * cell, top + row * cell
                d.rectangle([x, y, x + cell - 1, y + cell - 1], fill=255)
    return mask


def shadow(mask, scale, blur, opacity, dy):
    soft = mask.filter(ImageFilter.GaussianBlur(blur * scale)).point(lambda v: v * opacity // 255)
    return ImageChops.offset(soft, 0, dy * scale)


def cast(img, scale):
    """The cast standing on the floor of the panels, spaced evenly, scaled with nearest neighbour so
    each art pixel stays a crisp square."""
    floor = (HEIGHT - PANEL_INSET - 14) * scale
    sprites = []
    for name in LINEUP:
        frame = Image.open(os.path.join(CAST, name, "stand.png")).convert("RGBA")
        frame = frame.crop(frame.getbbox())
        w, h = frame.width // 8, frame.height // 8
        frame = frame.resize((w, h), Image.BOX).resize((w * CAST_CELL * scale, h * CAST_CELL * scale), Image.NEAREST)
        sprites.append(frame)
    span = (WIDTH - 2 * 70) * scale
    step = (span - sum(s.width for s in sprites)) / (len(sprites) - 1)
    x = 70 * scale
    for s in sprites:
        alpha = s.getchannel("A")
        ground = Image.new("L", img.size, 0)
        ground.paste(alpha, (int(x), floor - s.height))
        img.paste((120, 60, 70), (0, 0), shadow(ground, scale, 3, 60, 2))
        img.paste(s, (int(x), floor - s.height), s)
        x += s.width + step


def draw(scale):
    img = gradient(scale)
    panels(img, scale)
    mask = arrow(scale)
    img.paste((150, 70, 80), (0, 0), shadow(mask, scale, 4, 70, 2))
    img.paste(CLAWD, (0, 0), mask)
    cast(img, scale)
    return img


def main():
    os.makedirs(OUT, exist_ok=True)
    draw(1).save(os.path.join(OUT, "background.png"), optimize=True)
    draw(2).save(os.path.join(OUT, "background@2x.png"), optimize=True)
    print("Wrote", os.path.relpath(OUT))


if __name__ == "__main__":
    main()
