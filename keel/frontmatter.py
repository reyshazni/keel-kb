"""Parser for the YAML subset that doc frontmatter and keel.yaml use."""

import re
from collections.abc import Iterable

Meta = dict[str, str | list[str]]

_KEY = re.compile(r"^([A-Za-z_][\w-]*):\s*(.*)$")
_ITEM = re.compile(r"^\s*-\s+")
_CHILD = re.compile(r"^\s+([A-Za-z_][\w-]*):\s*(.*)$")
_QUOTED = 2
# One item of an inline list: quoted, where a comma is text and '' is one quote, or up to a comma.
_INLINE_ITEM = re.compile(r"""\s*("[^"]*"|'(?:[^']|'')*'|[^,]*)\s*(?:,|$)""")
# What YAML reads as more than plain text inside an inline list.
_NEEDS_QUOTES = re.compile(r"""^["'#&*!|>%@`]|[,\[\]{}]|:(\s|$)|\s#""")


def _scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= _QUOTED and value[0] == value[-1] and value[0] in "\"'":
        inner = value[1:-1]
        return inner.replace("''", "'") if value[0] == "'" else inner
    return value


def _value(raw: str) -> str | list[str]:
    if raw.startswith("[") and raw.endswith("]"):
        return [_scalar(item) for item in _INLINE_ITEM.findall(raw[1:-1]) if item.strip()]
    return [] if not raw else _scalar(raw)


def inline_list(items: Iterable[str]) -> str:
    """Write items as `[a, b]`, quoted where YAML would read them as something else."""
    return "[" + ", ".join(_quoted(i) if _NEEDS_QUOTES.search(i) else i for i in items) + "]"


def _quoted(item: str) -> str:
    return "'" + item.replace("'", "''") + "'" if '"' in item else f'"{item}"'


def parse_frontmatter(text: str) -> tuple[Meta, str, int]:
    """Split text into (meta, body, line where the body starts); no frontmatter gives empty meta."""
    lines = text.split("\n")
    end = _end(lines)
    if not end:
        return {}, text, 0
    return _parse_meta(lines[1:end])[0], "\n".join(lines[end + 1 :]), end + 1


def unread_lines(text: str) -> list[str]:
    """Return the frontmatter lines that parse_frontmatter skips: comments, and other YAML."""
    lines = text.split("\n")
    return _parse_meta(lines[1 : _end(lines)])[1]


def _end(lines: list[str]) -> int:
    """Return the index of the --- line that closes the frontmatter, or 0 without frontmatter."""
    if not lines[0].startswith("---"):
        return 0
    return next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), 0)


def _parse_meta(lines: list[str]) -> tuple[Meta, list[str]]:
    """Read `key: value`, `- item`, and indented `name: value` lines; return the others too."""
    meta: Meta = {}
    unread = []
    key = parent = None
    for line in lines:
        if line.lstrip().startswith("#"):
            unread.append(line.strip())
        elif match := _KEY.match(line):
            key = match.group(1)
            meta[key] = _value(match.group(2).strip())
            parent = key if not match.group(2).strip() else None
        elif parent and (child := _CHILD.match(line)):
            key = f"{parent}.{child.group(1)}"
            meta[key] = _value(child.group(2).strip())
        elif key and (item := _ITEM.match(line)):
            _append_item(meta, key, _scalar(line[item.end() :]))
        elif line.strip():
            unread.append(line.strip())
    return meta, unread


def _append_item(meta: Meta, key: str, item: str) -> None:
    items = meta.get(key)
    if not isinstance(items, list):
        items = meta[key] = []
    items.append(item)


def as_list(value: str | list[str] | None) -> list[str]:
    if not value:
        return []
    return value if isinstance(value, list) else [value]
