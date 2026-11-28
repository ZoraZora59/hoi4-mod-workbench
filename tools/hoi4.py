"""Windows 多模组工作台。需要 Python 3.12+，只使用标准库。"""

import argparse
import codecs
import ctypes
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import winreg


ROOT = Path(__file__).resolve().parents[1]
MODS = ROOT / "mods"


def game_path():
    if override := os.getenv("HOI4_GAME_DIR"):
        game = Path(override)
    else:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam = Path(winreg.QueryValueEx(key, "SteamPath")[0])
        libraries = (steam / "steamapps/libraryfolders.vdf").read_text("utf-8-sig")
        paths = re.findall(r'^\s*"path"\s+"([^"]+)"', libraries, re.M)
        roots = [steam] + [Path(p.replace("\\\\", "\\")) for p in paths]
        for library in roots:
            manifest = library / "steamapps/appmanifest_394360.acf"
            if manifest.is_file():
                match = re.search(r'"installdir"\s+"([^"]+)"', manifest.read_text("utf-8-sig"))
                if match:
                    game = manifest.parent / "common" / match[1]
                    if (game / "hoi4.exe").is_file():
                        break
        else:
            raise ValueError("找不到 Steam 版 HOI4。可设置 HOI4_GAME_DIR 指向 hoi4.exe 所在目录。")
    if not (game / "hoi4.exe").is_file():
        raise ValueError(f"找不到游戏可执行文件：{game}")
    return game.resolve()


def user_path():
    if override := os.getenv("HOI4_USER_DIR"):
        return Path(override).resolve()
    configured = game_settings(game_path())["gameDataPath"]
    documents = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, documents):
        raise ValueError("无法读取 Windows 文档目录。可设置 HOI4_USER_DIR。")
    path = Path(configured.replace("%USER_DOCUMENTS%", documents.value))
    if not path.is_absolute():
        raise ValueError("启动器使用了自定义的相对用户路径，请通过 HOI4_USER_DIR 指定其绝对位置。")
    return path


def game_settings(game):
    return json.loads((game / "launcher-settings.json").read_text("utf-8-sig"))


def mod_path(slug):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", slug):
        raise ValueError("标识应以小写英文字母开头，仅用小写字母、数字和下划线，最多 64 字符。")
    if re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]|ugc_\d+", slug):
        raise ValueError(f"模组标识与 Windows 或创意工坊的保留名称冲突：{slug}")
    return MODS / slug


def new_mod(mod, title, tags):
    for value in [title, *tags]:
        if not value.strip() or '"' in value or any(ord(c) < 32 for c in value):
            raise ValueError("名称和标签须为非空的单行文本，不含双引号或控制字符。")
    raw = game_settings(game_path())["rawVersion"]
    major, minor, *_ = raw.split(".")
    lines = ['version="0.1.0"', f'name="{title}"', f'supported_version="{major}.{minor}.*"']
    if tags:
        lines += ["tags={", *(f'\t"{tag}"' for tag in tags), "}"]
    mod.parent.mkdir(parents=True, exist_ok=True)
    # 同卷 rename 在 Windows 上会拒绝覆盖已有目录，也不会暴露只写了一半的新模组。
    with tempfile.TemporaryDirectory(dir=mod.parent) as staging:
        payload = Path(staging) / mod.name
        payload.mkdir()
        (payload / "descriptor.mod").write_text("\n".join(lines) + "\n", "utf-8", newline="\n")
        payload.rename(mod)
    print(f"已创建 {mod}")


def values(descriptor, key):
    matches = []
    for line in descriptor.splitlines():
        if re.match(rf"^\s*{key}\s*=", line):
            field = re.fullmatch(rf'\s*{key}\s*=\s*(?:"([^"]*)"|([^\s#"{{}}]+))\s*(?:#.*)?', line)
            if not field:
                raise ValueError(f"无法读取描述文件中的 {key} 字段，请逐行填写。")
            matches.append(field[1] if field[1] is not None else field[2])
    return matches


def check(mod):
    descriptor = (mod / "descriptor.mod").read_text("utf-8-sig")
    for key in ("name", "supported_version"):
        items = values(descriptor, key)
        if len(items) != 1 or not items[0].strip():
            raise ValueError(f"{mod.name}/descriptor.mod 需要唯一的 {key} 字段。")
    for key in ("path", "archive"):
        if values(descriptor, key):
            raise ValueError(f"请从包内 descriptor.mod 移除本机定位字段 {key}。")
    ids = values(descriptor, "remote_file_id")
    if ids and (len(ids) != 1 or not re.fullmatch(r"[1-9][0-9]*", ids[0])):
        raise ValueError("请核对 descriptor.mod 的 remote_file_id。")
    if ids:
        for other in mod.parent.glob("*/descriptor.mod"):
            if other.parent != mod and ids[0] in values(other.read_text("utf-8-sig"), "remote_file_id"):
                raise ValueError(f"{mod.name} 与 {other.parent.name} 使用了同一个工坊 ID：{ids[0]}")

    count = 0
    loc_root = mod / "localisation"
    for file in sorted(loc_root.rglob("*.yml")):
        if file == loc_root / "languages.yml":
            continue  # 游戏的多语言定义表使用另一种格式。
        data = file.read_bytes()
        if not data.startswith(codecs.BOM_UTF8):
            raise ValueError(f"{file} 需要 UTF-8 BOM。")
        lines = data.decode("utf-8-sig").splitlines()
        header = next((line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")), "")
        match = re.fullmatch(r"l_([a-z_]+):(?:[ \t]*#.*)?", header)
        if not match or not file.stem.endswith("_l_" + match[1]):
            raise ValueError(f"{file} 的首个语言头与文件名后缀不匹配。")
        if match[1] not in {"braz_por", "english", "french", "german", "japanese", "korean",
                            "polish", "russian", "simp_chinese", "spanish"}:
            print(f"提示：{file.name} 使用原版 1.20 未内置的语言 {match[1]}，请核对拼写或自定义语言。")
        count += 1
    print(f"{mod.name}：描述文件及 {count} 个本地化文件的编码和语言头检查通过。")
    return descriptor


def register(mod, descriptor):
    user = user_path()
    if not user.is_dir():
        raise ValueError(f"游戏用户目录不存在，请检查 HOI4_USER_DIR 或先启动一次游戏：{user}")
    folder = user / "mod"
    folder.mkdir(exist_ok=True)
    link = folder / mod.name
    outer = folder / f"{mod.name}.mod"
    has_link = os.path.lexists(link)
    if has_link and (not link.is_junction() or link.resolve() != mod.resolve()):
        raise ValueError(f"已存在其他目录或链接：{link}")
    if os.path.lexists(outer) and (not has_link or not outer.is_file() or outer.is_symlink()):
        raise ValueError(f"外部描述文件已被占用：{outer}")

    relative_path = "mod/" + mod.name
    target = descriptor.rstrip() + f'\npath="{relative_path}"\n'
    old = None
    if outer.exists():
        old = outer.read_text("utf-8-sig")
        paths = values(old, "path")
        if len(paths) != 1 or (user / paths[0]).resolve() != mod.resolve():
            raise ValueError(f"已有描述文件的 path 指向其他位置：{outer}")
        old_ids = values(old, "remote_file_id")
        if old_ids and old_ids != values(descriptor, "remote_file_id"):
            raise ValueError(f"工坊 ID 不一致。请核对条目和包内 descriptor.mod 后再登记：{old_ids}")
        if old == target:
            print(f"已登记，无需更新：{outer}")
            return
    if not has_link:
        command = ("$ErrorActionPreference='Stop'; New-Item -ItemType Junction "
                   "-Path $env:HOI4_LINK_TARGET_NAME -Target $env:HOI4_SOURCE_DIR | Out-Null")
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                       env={**os.environ, "HOI4_LINK_TARGET_NAME": str(link), "HOI4_SOURCE_DIR": str(mod)},
                       check=True)
    try:
        if not link.is_junction() or not (link / "descriptor.mod").samefile(mod / "descriptor.mod"):
            raise ValueError(f"目录联接回读失败：{link}")
        # 先写临时文件。首次登记使用 Windows rename 的独占行为，避免覆盖并发创建的文件。
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stream:
            temp = Path(stream.name)
        try:
            temp.write_text(target, "utf-8", newline="\n")
            if old is None:
                temp.rename(outer)
            else:
                if outer.read_text("utf-8-sig") != old:
                    raise ValueError(f"登记期间启动器更新了 {outer}，请重新运行。")
                temp.replace(outer)
        finally:
            temp.unlink(missing_ok=True)
    except (OSError, ValueError):
        if not has_link and not os.path.lexists(outer) and link.is_junction() and link.resolve() == mod.resolve():
            link.rmdir()
        raise
    print(f"已登记：{outer}\n  {link} → {mod}")


def editor(mod):
    if not (mod / "descriptor.mod").is_file():
        raise ValueError(f"找不到模组：{mod}")
    folder = ROOT / ".local"
    folder.mkdir(exist_ok=True)
    workspace = folder / f"{mod.name}.code-workspace"
    settings = {
        "hoi4ModUtilities.installPath": game_path().as_posix(),
        "hoi4ModUtilities.previewLocalisation": "Simplified Chinese",
        "cwtools.localisation.languages": ["English", "Chinese"],
        "files.associations": {p: "hoi4" for p in ("*.txt", "*.gfx", "*.gui", "*.asset")},
        "files.encoding": "utf8",
        "[yaml]": {"files.encoding": "utf8bom"},
    }
    data = {"folders": [{"path": f"../mods/{mod.name}"}], "settings": settings}
    workspace.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8", newline="\n")
    print(f'用 VS Code 打开：code "{workspace}"')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("doctor", help="显示本机游戏版本、文档和注册位置")
    reference = commands.add_parser("lookup", help="查询本机效果、触发器、修正说明和原版脚本用例")
    reference.add_argument("name", help="脚本标识符，例如 add_timed_idea")
    reference.add_argument("--json", action="store_true", help="输出 UTF-8 JSON，文件行号从 1 开始")
    logs = commands.add_parser("logs", help="保存对照日志，查看某个模组测试后新增的诊断")
    log_actions = logs.add_subparsers(dest="log_action", required=True)
    baseline = log_actions.add_parser("baseline", help="为模组保存当前对照运行的日志")
    baseline.add_argument("slug", help="项目内的模组目录名")
    baseline.add_argument("--replace", action="store_true", help="用当前对照运行替换已保存的快照")
    diff = log_actions.add_parser("diff", help="对比当前日志和此模组已保存的对照")
    diff.add_argument("slug", help="项目内的模组目录名")
    diff.add_argument("--json", action="store_true", help="输出包含原始记录、次数和行号的 JSON")
    create = commands.add_parser("new", help="创建独立的空白模组")
    create.add_argument("slug")
    create.add_argument("title")
    create.add_argument("--tag", action="append", default=[])
    for name, help_text in (("check", "检查描述与本地化文件"), ("link", "登记到本机启动器目录"),
                            ("editor", "生成单模组 VS Code 工作区")):
        commands.add_parser(name, help=help_text).add_argument("slug")
    args = parser.parse_args()
    if args.action == "logs":
        from hoi4_logs import capture, diff_logs, load_baseline, print_diff, save_baseline

        try:
            mod = mod_path(args.slug)
            descriptor = (mod / "descriptor.mod").read_text("utf-8-sig")
            path = ROOT / ".local" / "logs" / mod.name / "baseline.json"
            if args.log_action == "diff":
                base = load_baseline(path, mod.name)
            now = capture(user_path(), game_settings(game_path())["version"], mod.name)
            if args.log_action == "baseline":
                save_baseline(path, now, args.replace)
                print(f"已保存 {mod.name} 的对照日志：{', '.join(now['files'])}\n"
                      f"来源：{Path(now['user_dir']) / 'logs'}\n快照：{path}")
                return
            targets = {f"mod/{mod.name}.mod"}
            targets.update(f"mod/ugc_{v}.mod" for v in values(descriptor, "remote_file_id"))
            report = diff_logs(base, now, mod, targets)
        except (OSError, ValueError, KeyError) as exc:
            if getattr(args, "json", False):
                print(json.dumps({"error": str(exc)}, ensure_ascii=False))
            else:
                print(f"错误：{exc}", file=sys.stderr)
            sys.exit(2)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print_diff(report)
        if not report["complete"]:
            sys.exit(2)
        sys.exit(1 if report["changes"] else 0)
    if args.action == "lookup":
        from hoi4_lookup import lookup, print_lookup

        game = game_path()
        result = lookup(game, game_settings(game)["version"], args.name)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print_lookup(result)
        if not result["entries"] and not result["examples"]:
            sys.exit(1)
        return
    if args.action == "doctor":
        game = game_path()
        print(f"游戏：{game}\n版本：{game_settings(game)['version']}\n用户目录：{user_path()}"
              f"\n脚本参考：{game / 'documentation'}\nPython：{sys.version.split()[0]}")
        return
    mod = mod_path(args.slug)
    if args.action == "new":
        new_mod(mod, args.title, args.tag)
    elif args.action == "editor":
        editor(mod)
    else:
        descriptor = check(mod)
        if args.action == "link":
            register(mod, descriptor)


if __name__ == "__main__":
    # Windows 的管道默认可能是 GBK。与项目和 PowerShell 7 的 UTF-8 输出保持一致。
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"错误：{exc}")
