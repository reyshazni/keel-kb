"""Parser for the YAML subset that doc frontmatter and keel.yaml use."""

import re

Meta = dict[str, str | list[str]]

_KEY = re.compile(r"^([A-Za-z_][\w-]*):\s*(.*)$")
_ITEM = re.compile(r"^\s*-\s+")
_QUOTED = 2


def _scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= _QUOTED and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _value(raw: str) -> str | list[str]:
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        return [_scalar(item) for item in inner.split(",")] if inner else []
    return [] if not raw else _scalar(raw)


def parse_frontmatter(text: str) -> tuple[Meta, str, int]:
    """Split text into (meta, body, line where the body starts); no frontmatter gives empty meta."""
    if not text.startswith("---"):
        return {}, text, 0
    lines = text.split("\n")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return {}, text, 0
    meta: Meta = {}
    key = None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if match := _KEY.match(line):
            key = match.group(1)
            meta[key] = _value(match.group(2).strip())
        elif key and _ITEM.match(line):
            items = meta.get(key)
            if not isinstance(items, list):
                items = []
                meta[key] = items
            items.append(_scalar(_ITEM.sub("", line)))
    return meta, "\n".join(lines[end + 1 :]), end + 1


def as_list(value: str | list[str] | None) -> list[str]:
    if not value:
        return []
    return value if isinstance(value, list) else [value]
