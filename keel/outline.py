"""The headings, sections, and line ranges of a Markdown doc, for keel get."""

from keel.errors import KeelError
from keel.text import unfenced_lines

MAX_HEADING_LEVEL = 6


def line_range(lines: list[str], span: str | None) -> tuple[int, int]:
    """1-based inclusive (start, end) for a START:END span, or the whole file."""
    if not span:
        return 1, len(lines)
    start, _, end = span.partition(":")
    if not all(part.isdecimal() or not part for part in (start, end)):
        msg = "--lines takes START:END, for example 20:60"
        raise KeelError(msg)
    first, last = int(start or 1), min(len(lines), int(end or len(lines)))
    if not 1 <= first <= last:
        msg = f"--lines {span} holds no lines. This doc has lines 1 to {len(lines)}"
        raise KeelError(msg)
    return first, last


def sections(lines: list[str], section: str) -> list[tuple[int, int]]:
    """1-based inclusive (start, end) of each section whose heading holds the text."""
    target = section.lower().lstrip("# ").strip()
    headings = _headings(lines)
    found = [(i, level) for i, level, h in headings if target in h.lstrip("#").lower()]
    if not found:
        msg = "section not found. Headings: " + " | ".join(h.strip() for _, _, h in headings)
        raise KeelError(msg)
    return [(start, _section_end(headings, start, level, len(lines))) for start, level in found]


def _section_end(headings: list[tuple[int, int, str]], start: int, level: int, last: int) -> int:
    """Return the line before the next heading of the same or a higher level, else the last."""
    return next((i - 1 for i, lv, _ in headings if i > start and lv <= level), last)


def _headings(lines: list[str]) -> list[tuple[int, int, str]]:
    """(line number, level, line) for each heading outside fenced code blocks."""
    return [
        (number, len(line) - len(line.lstrip("#")), line)
        for number, line in unfenced_lines(lines)
        if _is_heading(line)
    ]


def _is_heading(line: str) -> bool:
    hashes = len(line) - len(line.lstrip("#"))
    return 1 <= hashes <= MAX_HEADING_LEVEL and line[hashes : hashes + 1] in {" ", "\t"}


def toc(lines: list[str]) -> list[str]:
    """Return one line per heading: line number, words until the next heading, the heading."""
    heads = [(i, line) for i, _, line in _headings(lines)]
    if not heads:
        return ["(no headings)"]
    bounds = [i for i, _ in heads[1:]] + [len(lines) + 1]
    rows = []
    for (start, head), stop in zip(heads, bounds, strict=True):
        words = sum(len(line.split()) for line in lines[start : stop - 1])
        rows.append(f"L{start:<5} {words:>5} words  {head}")
    return rows
