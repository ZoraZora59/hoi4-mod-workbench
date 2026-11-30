"""Rebuild the original Fenghuo Generals Workshop cover on Windows.

The three DDS layers come from commit c3be296. The original composition was
drawn at 1024x1024 in memory and exported at 512x512. The existing package is
never modified by default. Example from this directory:

    python full-cover.py --canvas output/cover-1024.png --preview output/cover-512.png

Uses Pillow and the local Windows fonts STZHONGS.TTF and msyhbd.ttc.
"""

import argparse
import math
import os
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps


HERE = Path(__file__).resolve().parent
LAYERS = HERE / "full-cover-layers"
ORIGINAL = HERE.parents[3] / "mods" / "fenghuo_generals" / "thumbnail.png"
SCALE = 2
SIZE = 512 * SCALE


def scaled(value):
    return round(value * SCALE)


def coordinates(*values):
    return tuple(scaled(value) for value in values)


def add_title(draw, label, font, center_y, spacing, fill, stroke=0):
    bounds = [font.getbbox(char) for char in label]
    widths = [right - left for left, top, right, bottom in bounds]
    gap = scaled(spacing)
    x = scaled(256) - (sum(widths) + gap * (len(label) - 1)) / 2
    y = scaled(center_y) - (min(b[1] for b in bounds) + max(b[3] for b in bounds)) / 2
    for char, box, width in zip(label, bounds, widths):
        draw.text((round(x - box[0]), round(y)), char, font=font, fill=fill,
                  stroke_width=scaled(stroke), stroke_fill=fill)
        x += width + gap


def paint_backdrop(canvas):
    pixels = canvas.load()
    grain = random.Random(11)
    for y in range(SIZE):
        fy = y / SCALE
        fade = 1
        if fy <= 333:
            fade = max(0, min(1, (fy - 222) / 114))
            fade = fade * fade * (3 - 2 * fade)
        for x in range(SIZE):
            edge = abs((x / SCALE - 256) / 256)
            grad = 0.9 - 0.45 * edge + 0.25 * math.cos((fy - 330) / 210)
            noise = grain.choice((-1, 0, 0, 0, 1))
            ink = (47 + 16 * grad + noise, 25 + 6 * grad + noise, 23 + 3 * grad + noise)
            shade = 1 - 0.15 * edge * edge - 0.03 * max(0, (33 - fy) / 33)
            pixels[x, y] = tuple(round(old * shade * (1 - fade) + new * fade)
                                 for old, new in zip(pixels[x, y], ink))


def render(font_dir):
    canvas = Image.new("RGB", (SIZE, SIZE), (49, 27, 23))
    panels = (
        ("su_yu", 0, 169, 0.50, 0.80),
        ("he_long", 169, 175, 0.45, 0.90),
        ("chen_geng", 344, 168, 0.50, 0.80),
    )
    for name, x, width, center, saturation in panels:
        with Image.open(LAYERS / f"{name}.dds") as source:
            panel = ImageOps.fit(source.convert("RGB"), coordinates(width, 335),
                                 method=Image.Resampling.LANCZOS, centering=(center, 0.32))
        panel = ImageEnhance.Color(panel).enhance(saturation)
        canvas.paste(ImageEnhance.Contrast(panel).enhance(1.06), coordinates(x, 0))
    draw = ImageDraw.Draw(canvas)
    for x in (168.5, 343.5):
        draw.line(coordinates(x, 0, x, 332), fill=(105, 91, 66), width=scaled(1))
        draw.line(coordinates(x + 1, 0, x + 1, 332), fill=(45, 45, 35), width=scaled(0.5))
    paint_backdrop(canvas)
    for left, right in ((23, 233), (279, 489)):
        draw.line(coordinates(left, 313, right, 313), fill=(166, 138, 93), width=scaled(0.65))
    points = []
    for i in range(10):
        angle = math.radians(-90 + i * 36)
        radius = 8.3 if i % 2 == 0 else 8.3 * 0.43
        points.append(coordinates(256 + radius * math.cos(angle), 313 + radius * math.sin(angle)))
    draw.polygon(points, fill=(205, 172, 114))
    title = ImageFont.truetype(str(font_dir / "STZHONGS.TTF"), scaled(104))
    subtitle = ImageFont.truetype(str(font_dir / "msyhbd.ttc"), scaled(15))
    add_title(draw, "烽火将星", title, 384, 3, (239, 220, 181), stroke=0.4)
    add_title(draw, "中国共产党将领扩展", subtitle, 464, 4, (211, 181, 136))
    draw.line(coordinates(24, 484, 488, 484), fill=(152, 119, 81), width=scaled(0.65))
    return canvas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font-dir", type=Path, default=Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts")
    parser.add_argument("--canvas", type=Path, help="write an optional 1024 × 1024 PNG")
    parser.add_argument("--preview", type=Path, help="write an optional 512 × 512 PNG")
    args = parser.parse_args()
    canvas = render(args.font_dir)
    preview = canvas.resize((512, 512), Image.Resampling.LANCZOS)
    if not (args.canvas or args.preview):
        with Image.open(ORIGINAL) as reference:
            if preview.size != reference.size or preview.tobytes() != reference.convert("RGB").tobytes():
                raise SystemExit("Rebuilt pixels differ from the bundled cover.")
        print("Verified all 512 × 512 RGB pixels against the bundled cover.")
        return
    for path, image in ((args.canvas, canvas), (args.preview, preview)):
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            image.save(path, "PNG", optimize=True)
            print(f"Exported {path}")


if __name__ == "__main__":
    main()
