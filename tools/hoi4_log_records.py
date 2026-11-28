"""Parse Hearts of Iron IV error records and compare their occurrence counts."""

from collections import Counter
import re


# Newer builds omit the C++ source field. Older logs include e.g. [parser.cpp:948]
# immediately after the game date, which is part of the diagnostic's identity.
_CLOCK_PREFIX = re.compile(
    r"^[ \t]*\[\d{2}:\d{2}:\d{2}(?:[.,]\d+)?\]"
    r"(?:\[(?:no_game_date|-?\d+\.\d{1,2}\.\d{1,2}(?:\.\d{1,2})?)\])?"
    r"(?::[ \t]?)?"
)


def parse_log(text: str) -> list[tuple[str, str, int]]:
    """Group a clock-prefixed record with all its continuation lines.

    In a headerless excerpt, an unindented line starts a new entry and indented
    lines continue it. Blank separators are ignored at the ends of records.
    """
    records = []
    lines = []
    first_line = 0
    timestamped = False

    def finish():
        while lines and not lines[-1].strip():
            lines.pop()
        if lines:
            raw = "".join(lines).rstrip("\r\n")
            normalized = raw.replace("\r\n", "\n").replace("\r", "\n")
            key = _CLOCK_PREFIX.sub("", normalized, count=1)
            if key.strip():
                records.append((key, raw, first_line))
        lines.clear()

    for number, line in enumerate(text.removeprefix("\ufeff").splitlines(keepends=True), 1):
        if not line.strip() and not lines:
            continue
        has_clock = _CLOCK_PREFIX.match(line) is not None
        if has_clock or (not timestamped and line.strip() and not line[0].isspace()):
            finish()
        if not lines:
            first_line = number
            timestamped = has_clock
        lines.append(line)
    finish()
    return records


def added_records(baseline: Counter[str], current: list[tuple[str, str, int]]) -> list[dict]:
    """Report each excess key at its first occurrence beyond the baseline count."""
    counts = Counter(key for key, _, _ in current)
    seen = Counter()
    added = []
    for key, raw, line in current:
        seen[key] += 1
        previous = baseline[key]
        if seen[key] == previous + 1:
            added.append({
                "key": key,
                "baseline_count": previous,
                "current_count": counts[key],
                "added_count": counts[key] - previous,
                "line": line,
                "raw": raw,
            })
    return added
