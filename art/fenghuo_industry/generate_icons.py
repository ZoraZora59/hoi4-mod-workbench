"""Render the original Industry Under Fire interface icons with Pillow 13."""

import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "mods" / "fenghuo_industry" / "gfx" / "interface" / "fhi"


def cog_points(cx, cy, outer, inner):
    points = []
    for i in range(48):
        angle = 2 * math.pi * (i - 3) / 48
        radius = outer if i % 6 in (1, 2, 3, 4) else inner
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return points


def company_badge(company):
    canvas = Image.new("RGBA", (128, 128))
    draw = ImageDraw.Draw(canvas)
    draw.polygon(cog_points(64, 64, 59, 51), fill="#1b1916")
    draw.polygon(cog_points(64, 64, 54, 46), fill="#aa8254")
    draw.ellipse((20, 20, 108, 108), fill="#31261e", outline="#e3bd7c", width=3)

    if company == "kang_tao":
        draw.ellipse((34, 34, 94, 94), outline="#68c9cb", width=4)
        draw.polygon(
            [(65, 36), (91, 80), (71, 73), (65, 62), (58, 73), (37, 80)],
            fill="#aff5ee",
            outline="#367981",
            width=2,
        )
        draw.rectangle((62, 85, 67, 97), fill="#aff5ee")
    else:
        draw.polygon(
            [(63, 30), (84, 61), (87, 73), (82, 88), (71, 96),
             (56, 97), (44, 91), (39, 80), (40, 65), (50, 49)],
            fill="#a9402e",
            outline="#f5cca6",
            width=3,
        )
        draw.arc((49, 61, 78, 88), 84, 212, fill="#ffd5a2", width=4)
        draw.line([(54, 55), (64, 42), (71, 55)], fill="#ffdc9e", width=3)

    return canvas


def kang_tao_equipment():
    scale = 4
    canvas = Image.new("RGBA", (128 * scale, 48 * scale))
    draw = ImageDraw.Draw(canvas)
    outline = [
        (4, 18), (11, 14), (25, 14), (31, 11), (49, 11), (53, 6),
        (68, 6), (75, 12), (98, 13), (107, 16), (123, 16), (123, 23),
        (105, 23), (101, 27), (77, 30), (74, 40), (65, 41), (61, 31),
        (54, 31), (48, 40), (42, 40), (44, 30), (30, 27), (24, 32),
        (12, 33), (5, 28),
    ]

    def scaled(vertices):
        return [(x * scale, y * scale) for x, y in vertices]

    draw.polygon(scaled(outline), fill="#151b20")
    draw.line(scaled(outline + [outline[0]]), fill="#111416", width=3 * scale)
    draw.polygon(
        scaled([(10, 19), (33, 15), (49, 13), (73, 14), (103, 18),
                (96, 23), (71, 26), (48, 24), (29, 22), (11, 27)]),
        fill="#68746f",
    )
    draw.polygon(
        scaled([(33, 15), (47, 12), (71, 15), (80, 17), (70, 22), (44, 21)]),
        fill="#bac2ae",
    )
    draw.line(scaled([(13, 23), (29, 18), (45, 18)]), fill="#889887", width=scale)
    draw.line(scaled([(55, 9), (69, 9), (74, 12)]), fill="#b3eeeb", width=scale)
    draw.line(scaled([(81, 21), (98, 19)]), fill="#83d8d2", width=scale)
    draw.line(scaled([(105, 19), (121, 19)]), fill="#bcc3ac", width=scale)
    draw.line(scaled([(66, 31), (68, 38)]), fill="#5a756d", width=2 * scale)
    return canvas


def save_dds(image, width, height, filename):
    path = OUTPUT / filename
    image.resize((width, height), Image.Resampling.LANCZOS).save(
        path, format="DDS", pixel_format="DXT5"
    )
    assert path.read_bytes()[84:88] == b"DXT5", path
    with Image.open(path) as decoded:
        assert decoded.size == (width, height) and decoded.mode == "RGBA", path
        decoded.load()


if __name__ == "__main__":
    OUTPUT.mkdir(parents=True, exist_ok=True)
    save_dds(company_badge("kang_tao"), 33, 32, "fhi_kang_tao_decision.dds")
    save_dds(company_badge("sinopec"), 33, 32, "fhi_sinopec_decision.dds")
    save_dds(company_badge("sinopec"), 64, 64, "fhi_sinopec_idea.dds")
    save_dds(kang_tao_equipment(), 128, 48, "fhi_kang_tao_equipment.dds")
