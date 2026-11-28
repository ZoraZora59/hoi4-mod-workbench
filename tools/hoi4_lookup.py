"""从当前游戏安装读取脚本文档和用例。所有行号均从 1 开始。"""

import difflib
from pathlib import Path
import re

from hoi4_examples import find_examples


REFERENCES = {
    "effect": "effects_documentation.md",
    "trigger": "triggers_documentation.md",
    "modifier": "modifiers_documentation.md",
}
KIND_NAMES = {"effect": "效果", "trigger": "触发器", "modifier": "修正"}
FIELDS = {
    "* Supported Scopes:": "scopes",
    "* Supported Targets:": "targets",
    "* **Categories**:": "categories",
    "* **Modified types**:": "modified_types",
}


def doc_sections(lines):
    start = None
    fenced = False
    for i, line in enumerate(lines):
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and line.startswith("## "):
            if start is not None:
                yield start, i
            start = i
    if start is not None:
        yield start, len(lines)


def read_entry(lines):
    fields = {key: [] for key in FIELDS.values()}
    description = []
    fenced = False
    for line in lines:
        if line.startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            prefix = next((p for p in FIELDS if line.startswith(p)), None)
            if prefix:
                fields[FIELDS[prefix]] = [v.strip() for v in line[len(prefix):].split(",") if v.strip()]
                continue
            if line.startswith("* **Description**:"):
                line = line.removeprefix("* **Description**:").lstrip()
        description.append(line)
    return {**fields, "description": "\n".join(description).strip()}


def lookup(game: Path, version: str, query: str):
    query = query.strip()
    if not re.fullmatch(r"[A-Za-z0-9_]+|[A-Za-z0-9_]*<[A-Za-z0-9_]+>[A-Za-z0-9_]*", query):
        raise ValueError("请输入单个脚本标识符，例如 add_timed_idea。")
    key = query.casefold()
    entries = []
    names = set()
    for kind, filename in REFERENCES.items():
        path = Path("documentation", filename)
        lines = (game / path).read_text("utf-8-sig").splitlines()
        for start, end in doc_sections(lines):
            name = re.sub(r"^<span\b[^>]*></span>\s*", "", lines[start][3:].strip())
            if not re.fullmatch(r"[A-Za-z0-9_<>]+", name):
                continue  # 跳过目录及按作用域编排的索引。
            names.add(name)
            exact = name.casefold() == key
            placeholder = re.search(r"<\w+>", name)
            if not exact and not placeholder:
                continue
            entry = read_entry(lines[start + 1:end])
            if not exact and not any(name.replace(placeholder[0], value).casefold() == key
                                     for value in entry["modified_types"]):
                continue
            entries.append({"name": name, "kind": kind, "path": path.as_posix(),
                            "line": start + 1, **entry})

    examples = [] if "<" in query or ">" in query else find_examples(game, key)
    suggestions = [] if entries else difflib.get_close_matches(key, sorted(names), n=4, cutoff=0.65)
    return {"query": query, "game_version": version, "game_dir": str(game), "entries": entries,
            "examples": examples, "suggestions": suggestions}


def print_lookup(result):
    print(f"{result['query']}  ·  {result['game_version']}\n游戏目录：{result['game_dir']}")
    for entry in result["entries"]:
        print(f"\n{KIND_NAMES[entry['kind']]}  {entry['name']}  ({entry['path']}:{entry['line']})")
        for key, label in (("scopes", "作用域"), ("targets", "目标"), ("categories", "修正分类")):
            if entry[key]:
                print(f"{label}：{', '.join(entry[key])}")
        if entry["description"]:
            print(entry["description"])
        types = entry["modified_types"]
        if types and entry["name"].casefold() == result["query"].casefold():
            more = f" 等 {len(types)} 项（--json 可查看完整清单）" if len(types) > 6 else ""
            print(f"适用类型：{', '.join(types[:6])}{more}")
    if not result["entries"]:
        print("\n本机效果、触发器和修正文档均未收录此名称。")
    if result["examples"]:
        print("\n原版脚本用例")
        for example in result["examples"]:
            print(f"\n{example['path']}:{example['line']}\n{example['snippet']}")
    elif "<" not in result["query"]:
        print("\n在检索范围内未找到该名称的原版脚本用例。")
    if result["suggestions"]:
        print(f"\n相近文档条目：{', '.join(result['suggestions'])}")
