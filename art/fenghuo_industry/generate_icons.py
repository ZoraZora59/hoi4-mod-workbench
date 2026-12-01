"""Render the original Industry Under Fire interface icons with Pillow 13."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "mods" / "fenghuo_industry" / "gfx" / "interface" / "fhi"


def lettering(draw, position, value, size, fill):
    font = ImageFont.truetype("msyhbd.ttc", size)
    draw.text(position, value, font=font, anchor="mm", fill=fill)


def company_badge(company):
    canvas = Image.new("RGBA", (128, 128))
    draw = ImageDraw.Draw(canvas)
    if company == "kang_tao":
        draw.polygon(
            [(8, 41), (30, 13), (98, 13), (120, 41),
             (120, 88), (100, 115), (28, 115), (8, 88)],
            fill="#11191d", outline="#d8ad64", width=5,
        )
        draw.polygon(
            [(64, 24), (89, 54), (75, 54), (64, 39), (53, 54), (39, 54)],
            fill="#65d3cc",
        )
        draw.line([(22, 86), (35, 86), (44, 98), (84, 98), (94, 86), (106, 86)],
                  fill="#65d3cc", width=4)
        lettering(draw, (64, 72), "康陶", 33, "#fcf0c8")
    else:
        draw.ellipse((7, 7, 121, 121), fill="#9d1926", outline="#f1e6da", width=5)
        draw.arc((24, 20, 104, 100), 188, 349, fill="#ffd589", width=7)
        draw.polygon([(43, 60), (54, 53), (64, 33), (77, 52), (84, 61)],
                     fill="#f7ead8")
        lettering(draw, (64, 74), "中国石化", 21, "#fff5e5")
        lettering(draw, (64, 94), "SINOPEC", 15, "#ffd589")
    return canvas


def archive_badge(company):
    canvas = Image.new("RGBA", (128, 128))
    draw = ImageDraw.Draw(canvas)
    background = {
        "gongxian": "#29343a",
        "minsheng": "#1b4252",
        "steel_relocation": "#dedbd2",
        "central_electrical": "#e7d9ba",
    }[company]
    draw.ellipse((7, 7, 121, 121), fill=background, outline="#b29367", width=5)

    if company == "gongxian":
        for centre in (50, 78):
            draw.line([(centre - 32, 64), (centre, 44), (centre + 32, 64),
                       (centre, 84), (centre - 32, 64)], fill="#f5d398", width=6)
    elif company == "minsheng":
        draw.line([(14, 64), (64, 34), (114, 64), (64, 94), (14, 64)],
                  fill="#f5dfad", width=5)
        lettering(draw, (49, 64), "生", 26, "#f5dfad")
        lettering(draw, (79, 64), "民", 26, "#f5dfad")
    elif company == "steel_relocation":
        draw.arc((19, 18, 99, 105), 115, 245, fill="#1d568e", width=7)
        draw.arc((29, 18, 109, 105), -65, 65, fill="#1d568e", width=7)
        draw.line([(64, 20), (64, 107)], fill="#1d568e", width=6)
        draw.line([(37, 51), (87, 94)], fill="#272826", width=8)
        draw.line([(91, 51), (41, 94)], fill="#272826", width=8)
        draw.line([(27, 57), (45, 40)], fill="#272826", width=10)
        draw.line([(83, 39), (101, 56)], fill="#272826", width=10)
        draw.arc((53, 26, 75, 53), 8, 172, fill="#272826", width=5)
        draw.line([(59, 50), (64, 64), (74, 86)], fill="#272826", width=4)
        draw.line([(69, 50), (64, 64), (54, 86)], fill="#272826", width=4)
    else:
        for inset in (22, 30, 38):
            draw.arc((inset, inset - 4, 128 - inset, 124 - inset),
                     108, 432, fill="#282824", width=4)
        lettering(draw, (64, 44), "電", 23, "#282824")
        lettering(draw, (64, 67), "工", 22, "#282824")
        lettering(draw, (64, 100), "資", 22, "#282824")

    return canvas


def atlas_badges():
    names = ("dasheng", "mawei", "chafang", "refugee_textile", "yanchang", "yumen")
    with Image.open(Path(__file__).with_name("historical_badges.png")) as atlas_file:
        atlas = atlas_file.convert("RGBA")
    width, height = atlas.size
    for index, name in enumerate(names):
        row, column = divmod(index, 3)
        emblem = atlas.crop(
            (column * width // 3, row * height // 2,
             (column + 1) * width // 3, (row + 1) * height // 2)
        )
        bounds = emblem.getchannel("A").point(lambda alpha: 255 if alpha > 80 else 0).getbbox()
        if bounds is None:
            raise ValueError(f"No opaque artwork in atlas cell {name}")
        emblem = ImageOps.contain(emblem.crop(bounds), (116, 116), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (128, 128))
        canvas.alpha_composite(emblem, ((128 - emblem.width) // 2, (128 - emblem.height) // 2))
        yield name, canvas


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
    save_dds(company_badge("kang_tao"), 64, 64, "fhi_kang_tao_idea.dds")
    save_dds(company_badge("sinopec"), 64, 64, "fhi_sinopec_idea.dds")
    save_dds(kang_tao_equipment(), 128, 48, "fhi_kang_tao_equipment.dds")

    history_slots = {
        "gongxian": ("idea", "decision"),
        "mawei": ("idea",),
        "chafang": ("idea", "decision"),
        "dasheng": ("idea",),
        "minsheng": ("decision",),
        "steel_relocation": ("decision",),
        "central_electrical": ("idea", "decision"),
        "refugee_textile": ("idea",),
        "yanchang": ("decision",),
        "yumen": ("decision",),
    }
    historical_icons = dict(atlas_badges())
    for name in ("gongxian", "minsheng", "steel_relocation", "central_electrical"):
        historical_icons[name] = archive_badge(name)

    for name, slots in history_slots.items():
        for slot in slots:
            width, height = (64, 64) if slot == "idea" else (33, 32)
            save_dds(historical_icons[name], width, height, f"fhi_{name}_{slot}.dds")
