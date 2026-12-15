"""Parser for the YAML subset that doc frontmatter and keel.yaml use."""

import re

Meta = dict[str, str | list[str]]

_KEY = re.compile(r"^([A-Za-z_][\w-]*):\s*(.*)$")
_ITEM = re.compile(r"^\s*-\s+")
_CHILD = re.compile(r"^\s+([A-Za-z_][\w-]*):\s*(.*)$")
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
    return _parse_meta(lines[1:end]), "\n".join(lines[end + 1 :]), end + 1


def _parse_meta(lines: list[str]) -> Meta:
    """Read `key: value` lines, `- item` lists, and indented `name: value` as `key.name`."""
    meta: Meta = {}
    key = parent = None
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if match := _KEY.match(line):
            key = match.group(1)
            meta[key] = _value(match.group(2).strip())
            parent = key if not match.group(2).strip() else None
        elif parent and (child := _CHILD.match(line)):
            key = f"{parent}.{child.group(1)}"
            meta[key] = _value(child.group(2).strip())
        elif key and (item := _ITEM.match(line)):
            _append_item(meta, key, _scalar(line[item.end() :]))
    return meta


def _append_item(meta: Meta, key: str, item: str) -> None:
    items = meta.get(key)
    if not isinstance(items, list):
        items = meta[key] = []
    items.append(item)


def as_list(value: str | list[str] | None) -> list[str]:
    if not value:
        return []
    return value if isinstance(value, list) else [value]
