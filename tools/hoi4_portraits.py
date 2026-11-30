"""用《烽火将星》的美术母稿核对或导出具名肖像、通用军官肖像及独立包封面。"""

import argparse
import io
import json
from pathlib import Path
import sys
import tempfile

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageOps
except ImportError:
    raise SystemExit("请先安装肖像导出的依赖：python -m pip install Pillow==13.0.0")


ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "art/fenghuo_generals/portraits"
MAIN_MOD = ROOT / "mods/fenghuo_generals"
PORTRAIT_MOD = ROOT / "mods/fenghuo_portraits"
GENERIC_DIR = Path("gfx/leaders/fhj_portraits")
LARGE = (156, 210)
SMALL = (65, 67)


def center(values):
    if (not isinstance(values, list) or len(values) != 2
            or not all(type(v) in (int, float) and 0 <= v <= 1 for v in values)):
        raise ValueError("裁切中心必须为两个 0 到 1 之间的数")
    return tuple(values)


def crop(image, box):
    if (not isinstance(box, list) or len(box) != 4 or not all(type(v) is int for v in box)
            or not (0 <= box[0] < box[2] <= image.width and 0 <= box[1] < box[3] <= image.height)):
        raise ValueError(f"裁切框须为 {image.width}×{image.height} 图内的像素矩形 [左, 上, 右, 下]")
    return image.crop(box)


def officer_small_portrait(source, focus):
    """Leave the role glyph to the game and put the paper under its anchor."""
    scale = 4
    size = tuple(length * scale for length in SMALL)
    canvas = Image.new("RGBA", size)
    frame = Image.new("RGBA", size)
    paper = Image.new("RGBA", size)

    def px(*coordinates):
        return tuple(coordinate * scale for coordinate in coordinates)

    draw = ImageDraw.Draw(frame)
    draw.rectangle(px(4, 5, 42, 58), fill="#181c1c", outline="#646b6b", width=scale)
    draw.line(px(5, 57, 5, 6, 41, 6), fill="#8a8d86", width=scale)
    draw.rectangle(px(6, 7, 40, 56), fill="#383c3c")
    # Preserve the approved square crop's vertical framing inside the narrower frame.
    square_crop = ImageOps.fit(source, size, Image.Resampling.LANCZOS, centering=focus)
    photo = ImageOps.fit(square_crop, px(33, 48), Image.Resampling.LANCZOS)
    frame.paste(photo, px(7, 8))

    draw = ImageDraw.Draw(paper)
    draw.rectangle(px(32, 28, 61, 59), fill="#decaa3", outline="#8f7855", width=scale)
    draw.line(px(33, 58, 33, 29, 60, 29), fill="#e9d8b6", width=scale)
    draw.line(px(36, 32, 45, 32), fill="#9f8c6b", width=scale)
    draw.line(px(47, 32, 53, 32), fill="#b3a082", width=scale)
    draw.line(px(36, 35, 41, 35), fill="#ad9977", width=scale)

    for layer, angle, center_xy in ((frame, 4, px(23, 32)), (paper, -5, px(47, 44))):
        layer = layer.rotate(angle, Image.Resampling.BICUBIC, center=center_xy)
        shadow = Image.new("RGBA", size)
        shadow.putalpha(layer.getchannel("A").filter(ImageFilter.GaussianBlur(1.4 * scale)))
        canvas.alpha_composite(shadow, dest=px(1, 2))
        canvas.alpha_composite(layer)
    return canvas.resize(SMALL, Image.Resampling.LANCZOS)


def dds(image):
    output = io.BytesIO()
    image.convert("RGBA").save(output, format="DDS", pixel_format="DXT5")
    data = output.getvalue()
    if data[84:88] != b"DXT5":
        raise ValueError("当前 Pillow 未输出 DXT5。请安装 Pillow==13.0.0")
    return data


def select_names(recipes, slugs):
    for slug in recipes:
        if not slug.isascii() or not slug.replace("_", "").isalnum():
            raise ValueError(f"裁切清单中的人物主干无效：{slug!r}")
    selected = list(dict.fromkeys(slugs)) or list(recipes)
    unknown = set(selected) - recipes.keys()
    if unknown:
        raise ValueError("裁切清单中没有：" + "、".join(sorted(unknown)))
    return selected


def named_portraits(slugs):
    recipes = json.loads((ART / "crops.json").read_text(encoding="utf-8"))
    masters = ART / "masters"
    if not slugs:
        extra = {p.stem for p in masters.glob("*.webp")} - recipes.keys()
        if extra:
            raise ValueError("母稿缺少裁切配置：" + "、".join(sorted(extra)))
    textures = {}
    for slug in select_names(recipes, slugs):
        recipe = recipes[slug]
        with Image.open(masters / f"{slug}.webp") as master:
            large = ImageOps.fit(master, LARGE, Image.Resampling.LANCZOS,
                                 centering=center(recipe["large_center"]))
            if "small_from_large" in recipe:
                small_source = crop(large, recipe["small_from_large"])
                small_focus = (0.5, 0.5)
            else:
                small_source = master
                small_focus = center(recipe["small_center"])
            if recipe.get("scientist", False):
                small = ImageOps.fit(small_source, SMALL, Image.Resampling.LANCZOS,
                                     centering=small_focus)
            else:
                small = officer_small_portrait(small_source, small_focus)
        textures[f"{slug}_large.dds"] = dds(large)
        textures[f"{slug}_small.dds"] = dds(small)
    return textures


def generic_portraits(source, slugs):
    officers = {entry["name"]: entry for entry in source["portraits"]}
    if len(officers) != len(source["portraits"]):
        raise ValueError("通用肖像清单含有重名的军官")
    small_focus = center(source["centering"])
    large_focus = center(source["original_large_centering"])
    textures = {}
    with Image.open(ART / "legacy" / source["file"]) as sheet:
        atlas = sheet.convert("RGB")
        for slug in select_names(officers, slugs):
            tile = crop(atlas, officers[slug]["source_box_xyxy_exclusive"])
            for suffix, size, focus in (("", LARGE, large_focus), ("_small", SMALL, small_focus)):
                picture = ImageOps.fit(tile, size, Image.Resampling.LANCZOS, centering=focus)
                textures[f"{slug}{suffix}.dds"] = dds(picture)
    return textures


def portrait_pack_cover(source):
    with Image.open(ART / "legacy" / source["file"]) as master:
        cover = master.convert("RGB").resize((512, 512), Image.Resampling.LANCZOS)
    output = io.BytesIO()
    cover.save(output, format="PNG", optimize=True)
    return {"thumbnail.png": output.getvalue()}


def check_files(files, locations, full_portrait_set):
    differences = []
    for location in locations:
        for name, data in files.items():
            path = location / name
            if not path.is_file():
                differences.append(f"游戏包缺少 {path.relative_to(ROOT)}")
            elif path.read_bytes() != data:
                differences.append(f"内容有差异 {path.relative_to(ROOT)}")
        if full_portrait_set:
            for path in sorted(location.glob("*.dds")):
                if path.name not in files:
                    differences.append(f"游戏包中有未登记的纹理 {path.relative_to(ROOT)}")
    return differences


def write_texture(path, data):
    # Leave identical files alone and never expose a partially written texture.
    if path.is_file() and path.read_bytes() == data:
        return
    temp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    pending = Path(temp.name)
    try:
        with temp:
            temp.write(data)
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    kind = parser.add_mutually_exclusive_group()
    kind.add_argument("--generic", action="store_true",
                      help="导出通用军官肖像；检查时同时核对主模组和独立肖像包")
    kind.add_argument("--portrait-pack-cover", action="store_true", help="处理独立肖像包的 thumbnail.png")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="逐字节核对游戏包中的文件，无文件写入（默认）")
    mode.add_argument("--output", type=Path, metavar="目录",
                      help="将所选纹理或封面导出一份至指定目录")
    parser.add_argument("slugs", nargs="*", metavar="人物主干",
                        help="例如 liu_bocheng；通用肖像用 male_01、female_04。省略时处理完整套图")
    args = parser.parse_args()
    if args.portrait_pack_cover and args.slugs:
        parser.error("独立包封面不接受人物主干")
    try:
        if args.generic or args.portrait_pack_cover:
            sources = json.loads((ART / "legacy/sources.json").read_text(encoding="utf-8"))
        if args.generic:
            files = generic_portraits(sources["generic_officers"], args.slugs)
            locations = (MAIN_MOD / GENERIC_DIR, PORTRAIT_MOD / GENERIC_DIR)
        elif args.portrait_pack_cover:
            files = portrait_pack_cover(sources["portrait_pack_cover"])
            locations = (PORTRAIT_MOD,)
        else:
            files = named_portraits(args.slugs)
            locations = (MAIN_MOD / "gfx/leaders/fhj",)

        label = "独立肖像包封面" if args.portrait_pack_cover else f"{len(files) // 2} 人、{len(files)} 张 DDS"
        if args.output is not None:
            if (args.portrait_pack_cover
                    and (args.output / "thumbnail.png").resolve() == (MAIN_MOD / "thumbnail.png").resolve()):
                raise ValueError("此封面属于独立肖像包，请指定其他输出目录")
            args.output.mkdir(parents=True, exist_ok=True)
            for name, data in files.items():
                write_texture(args.output / name, data)
            print(f"已导出 {label} 至 {args.output}。")
            return 0

        differences = check_files(files, locations, not args.slugs and not args.portrait_pack_cover)
        if differences:
            print("\n".join(differences), file=sys.stderr)
            return 1
        count = len(locations) * len(files)
        print(f"已核对 {label}，与 {len(locations)} 个模组中的 {count} 个文件逐字节一致。")
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"肖像导出检查失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
