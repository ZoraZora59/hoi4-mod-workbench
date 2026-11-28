"""按模组保存一份对照日志，比较每条诊断的出现次数。"""

import codecs
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import chain
import json
import os
from pathlib import Path
import re
import tempfile

from hoi4_log_records import added_records, parse_log


LOG_FILES = ("error.log", "text.log")


def read_log(path):
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        data = stream.read()
    after = path.stat()
    if (not os.path.samestat(before, after) or before.st_mtime_ns != after.st_mtime_ns
            or before.st_size != after.st_size or len(data) != after.st_size):
        raise ValueError(f"读取时日志发生了变化，请在本轮测试结束后重试：{path}")
    encoding = "utf-16" if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) else "utf-8-sig"
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError as exc:
        raise ValueError(f"无法按 {encoding} 读取 {path}，请检查文件编码（字节 {exc.start}）。") from exc
    return {"mtime_ns": after.st_mtime_ns, "text": text}


def valid_load_config(data):
    return isinstance(data, dict) and all(isinstance(data.get(k), list) and
                                          all(isinstance(v, str) for v in data[k])
                                          for k in ("enabled_mods", "disabled_dlcs"))


def capture(user, version, slug):
    files = {}
    for name in LOG_FILES:
        path = user / "logs" / name
        if name == "text.log" and not path.exists():
            continue
        if not path.is_file():
            raise ValueError(f"缺少游戏日志 {path}，请先完成一次测试，并核对游戏用户目录。")
        files[name] = read_log(path)
    config = None
    load_file = user / "dlc_load.json"
    if load_file.is_file():
        try:
            data = json.loads(load_file.read_text("utf-8-sig"))
            if valid_load_config(data):
                config = {k: data[k] for k in ("enabled_mods", "disabled_dlcs")}
        except (OSError, ValueError):
            pass  # 启动器配置只用于提示，日志仍然可以比较。
    revision = None
    rev_file = user / "logs" / "code_revisions.log"
    if rev_file.is_file():
        match = re.search(r"^game_hash_long:\s*([0-9a-fA-F]+)\s*$",
                          rev_file.read_text("utf-8-sig", errors="replace"), re.M)
        if match:
            revision = match[1]
    return {"format": 1, "mod": slug, "captured_at": datetime.now(timezone.utc).isoformat(),
            "user_dir": str(user), "game_version": version, "run_revision": revision,
            "load_config": config, "files": files}


def save_baseline(path, snapshot, replace):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        temp.write_text(json.dumps(snapshot, ensure_ascii=False), "utf-8")
        if replace:
            temp.replace(path)
        else:
            # Windows rename 在目标已存在时拒绝覆盖，包括两次首次保存并发的情况。
            try:
                temp.rename(path)
            except FileExistsError:
                raise ValueError(f"此模组已有对照日志。确认要更新时请加 --replace：{path}") from None
    finally:
        temp.unlink(missing_ok=True)


def load_baseline(path, slug):
    if not path.is_file():
        raise ValueError(f"尚未保存对照日志。完成对照运行后执行 logs baseline {slug}。")
    try:
        snapshot = json.loads(path.read_text("utf-8"))
        if snapshot["format"] != 1 or snapshot["mod"] != slug or "error.log" not in snapshot["files"]:
            raise ValueError
        for name, file in snapshot["files"].items():
            if name not in LOG_FILES or not isinstance(file["text"], str) or not isinstance(file["mtime_ns"], int):
                raise ValueError
        if not all(isinstance(snapshot[k], str) for k in ("game_version", "captured_at", "user_dir")):
            raise ValueError
        datetime.fromisoformat(snapshot["captured_at"])
        config = snapshot["load_config"]
        if config is not None and not valid_load_config(config):
            raise ValueError
        return snapshot
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"对照快照格式无效，请核对或使用 --replace 重新保存：{path}") from exc


def context_warnings(base, now, target_mods):
    warnings = []
    if base["game_version"] != now["game_version"]:
        warnings.append(f"采集时的游戏安装版本已变化：{base['game_version']} → {now['game_version']}。")
    if base.get("run_revision") and now.get("run_revision") and base["run_revision"] != now["run_revision"]:
        warnings.append("code_revisions.log 表明两轮实际运行的游戏构建不同。")
    if Path(base["user_dir"]) != Path(now["user_dir"]):
        warnings.append(f"两次使用了不同的用户目录：{base['user_dir']} → {now['user_dir']}。")
    elif base["files"] == now["files"]:
        warnings.append("日志内容和修改时间均与对照相同，无法确认已进行了新一轮测试。")
    old, new = base["load_config"], now["load_config"]
    if new is not None:
        enabled = [p.replace("\\", "/").casefold() for p in new["enabled_mods"]]
        if target_mods.isdisjoint(enabled):
            warnings.append("当前 dlc_load.json 未列出目标模组，请核对本轮使用的播放集。")
        elif len(target_mods.intersection(enabled)) > 1:
            warnings.append("当前配置同时列出目标模组的本地版和工坊版，请核对实际加载的副本。")
    if old is not None:
        previous = [p.replace("\\", "/").casefold() for p in old["enabled_mods"]]
        prior_targets = target_mods.intersection(previous)
        if prior_targets:
            warnings.append(f"对照配置已包含目标模组（{', '.join(sorted(prior_targets))}），"
                            "两轮共有的诊断只显示超出对照的次数。")
    if old is None or new is None:
        warnings.append("缺少可用的启动器配置，无法核对两次采集时的 DLC 和其他模组。")
    else:
        current_targets = target_mods.intersection(enabled)
        if prior_targets and current_targets and current_targets != prior_targets:
            warnings.append(f"本轮目标副本变为 {', '.join(sorted(current_targets))}。")
        if [p for p in previous if p not in target_mods] != [p for p in enabled if p not in target_mods]:
            warnings.append("两次采集时，其他启用模组或其加载顺序不同。")
        if set(old["disabled_dlcs"]) != set(new["disabled_dlcs"]):
            warnings.append("两次采集时的禁用 DLC 列表不同。")
    return warnings


# 先用文件名末尾缩小候选范围，再核对完整相对路径。路径可含中文或空格。
FILE_END = re.compile(r"""[^\s/\\:"'<>|()[\],;=]+\.[\w]+""")


def mark_mod_files(mod, user_dir, target_mods, changes):
    candidates = defaultdict(list)
    source_paths = (f.relative_to(mod).as_posix() for f in mod.rglob("*") if f.is_file())
    roots = (mod.as_posix(), (user_dir / "mod" / mod.name).as_posix(), f"mod/{mod.name}")
    for path in chain(source_paths, target_mods):
        match = FILE_END.search(path.casefold().rsplit("/", 1)[-1])
        if match:
            candidates[match[0]].append(path)
    for change in changes:
        message = change["raw"].replace("\\", "/").casefold()
        matches = set()
        for token in set(FILE_END.findall(message)):
            for path in candidates.get(token, ()):
                allowed = (user_dir.as_posix(),) if path in target_mods else roots
                prefix = "|".join(re.escape(root.casefold()) for root in allowed)
                # 不把明确指向其他工坊条目的绝对路径按文件名后缀归到本模组。
                pattern = rf"(?<![\w./-])(?:(?:{prefix}|\.)/)?{re.escape(path.casefold())}(?![\w-]|\.\w)"
                if re.search(pattern, message):
                    matches.add(path)
        change["mod_files"] = sorted(matches)


def diff_logs(base, now, mod, target_mods):
    warnings = context_warnings(base, now, target_mods)
    changes = []
    complete = True
    for name in LOG_FILES:
        old = base["files"].get(name)
        new = now["files"].get(name)
        if new is None:
            if old is not None:
                complete = False
                warnings.append(f"当前缺少对照中存在的 {name}，此次只返回可比较文件的结果。")
            else:
                warnings.append(f"两次均无 {name}，本次只比较 error.log。")
            continue
        if old is None:
            warnings.append(f"对照中没有 {name}，当前该文件的记录均按首次出现列出。")
        counts = Counter(key for key, _, _ in parse_log(old["text"])) if old is not None else Counter()
        for change in added_records(counts, parse_log(new["text"])):
            changes.append({"file": name, **change})
    if changes:
        mark_mod_files(mod, Path(now["user_dir"]), target_mods, changes)
    return {"mod": mod.name, "baseline_at": base["captured_at"], "compared_at": now["captured_at"],
            "game_version": now["game_version"], "log_dir": str(Path(now["user_dir"]) / "logs"),
            "complete": complete, "added_count": sum(row["added_count"] for row in changes),
            "changes": changes, "warnings": warnings}


def print_diff(report):
    baseline_time = datetime.fromisoformat(report["baseline_at"]).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
    print(f"{report['mod']}  ·  相对 {baseline_time} 的对照新增 "
          f"{report['added_count']} 次诊断，共 {len(report['changes'])} 种\n日志目录：{report['log_dir']}")
    for warning in report["warnings"]:
        print(f"提示：{warning}")
    for row in report["changes"]:
        print(f"\n{row['file']}:{row['line']}  +{row['added_count']} 次"
              f"（对照 {row['baseline_count']} → 本轮 {row['current_count']}）")
        if row["mod_files"]:
            print(f"匹配模组路径：{', '.join(row['mod_files'])}")
        print(row["raw"])
