"""Find usage in the installed game's loose Clausewitz gameplay scripts."""

from pathlib import Path
import re


_SCRIPT_DIRS = ("events", "common", "history")
_NON_GAMEPLAY_DIRS = {"docs", "documentation", "examples", "samples", "tests"}
_REFERENCE_FILE = re.compile(
    r"^(?:[\d_]*)(?:(?:readme|docs?|documentation|examples?|samples?|tests?|debug)(?:[ _.-]|$)"
    r"|template(?:_organization)?$)", re.IGNORECASE
)
_TOKENS = re.compile(
    r'\#[^\n]*|"(?:\\[\s\S]|[^"\\])*(?:"|\Z)|[{}]|[!<>=?]=|[=<>]|[^\s#"{}!=<>?]+|[!?]'
)
_OPERATORS = {"=", "==", "!=", ">", ">=", "<", "<=", "?="}


def _script_files(game: Path):
    packages = [game]
    for folder in (game / "dlc", game / "integrated_dlc"):
        if folder.is_dir():
            packages.extend(sorted(p for p in folder.iterdir() if p.is_dir()))
    for package in packages:
        for name in _SCRIPT_DIRS:
            area = package / name
            if not area.is_dir():
                continue
            for directory, folders, files in area.walk():
                folders[:] = sorted(f for f in folders if f.lower() not in _NON_GAMEPLAY_DIRS)
                for file in sorted(files):
                    if file.lower().endswith(".txt") and not _REFERENCE_FILE.match(file[:-4]):
                        yield directory / file


def _snippet(text, start, value, tokens):
    # Bound both work and displayed text for large condition/effect blocks.
    cutoff = start + 480
    end = value.end()
    if value[0] == "{":
        depth = 1
        for token in tokens:
            end = token.end()
            if end > cutoff:
                break
            if token[0] == "{":
                depth += 1
            elif token[0] == "}":
                depth -= 1
                if not depth:
                    break
    excerpt = text[start:min(end, cutoff)]
    indent = re.match(r"[ \t]*", text[text.rfind("\n", 0, start) + 1:start])[0]
    lines = excerpt.split("\n")
    body = [lines[0], *(line.removeprefix(indent) for line in lines[1:8])]
    result = "\n".join(body).rstrip()
    return result + " …" if end > cutoff or len(lines) > 8 else result


def find_examples(game: Path, name: str) -> list[dict]:
    """Return up to three actual left-hand uses, at most one per script file."""
    if not name or not name.isascii() or not re.fullmatch(r"[A-Za-z0-9_:.@-]+", name):
        return []
    key = name.lower()
    needle = key.encode("ascii")
    examples = []
    for path in _script_files(game):
        data = path.read_bytes()
        if needle not in data.lower():
            continue
        try:
            source = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            source = data.decode("cp1252", errors="replace")
        source = source.replace("\r\n", "\n").replace("\r", "\n")
        tokens = (token for token in _TOKENS.finditer(source) if not token[0].startswith("#"))
        lhs = operator = None
        for value in tokens:
            if (lhs is not None and lhs[0].lower() == key and operator[0] in _OPERATORS
                    and value[0] not in _OPERATORS and value[0] != "}"):
                examples.append({
                    "path": path.relative_to(game).as_posix(),
                    "line": source.count("\n", 0, lhs.start()) + 1,
                    "snippet": _snippet(source, lhs.start(), value, tokens),
                })
                break
            lhs, operator = operator, value
        if len(examples) == 3:
            break
    return examples
