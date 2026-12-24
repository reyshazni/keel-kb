"""The block keel owns in a user's Markdown file. Every other byte is the user's."""

import re
from collections.abc import Iterator

from keel.errors import KeelError

BEGIN = "<!-- BEGIN:keel -->"
END = "<!-- END:keel -->"
_OPEN = re.compile(r"^ {0,3}((?:(?:[-*+]|\d{1,9}[.)])[ \t]+)+)?(`{3,}|~{3,})")
_CLOSE = re.compile(r"^( *)(`{3,}|~{3,})[ \t]*$")
_CODE_INDENT = 4  # Four columns make indented code in CommonMark, and a tab is four columns.
_LINE = re.compile(r"[^\r\n]*(?:\r\n|\n|\r|$)")


def _lines(text: str) -> list[str]:
    """Split on CR, LF, and CRLF only. str.splitlines also splits on U+2028 and others."""
    return [m.group() for m in _LINE.finditer(text) if m.group()]


def _marker(line: str) -> str:
    """Return the line without its ends, or "" when it is indented 4 columns or more."""
    line = line.strip("\r\n").expandtabs(_CODE_INDENT)
    return line.strip(" ") if len(line) - len(line.lstrip(" ")) < _CODE_INDENT else ""


_Fence = tuple[str, int, int | None]  # Mark, widest closing indent, list item content indent.


def _fence_after(fence: _Fence | None, line: str) -> _Fence | None:
    """Return the open fence once line is read, None if none is."""
    line = line.expandtabs(4)  # Tabs count as columns to the next stop of four, as in CommonMark.
    if fence:
        found = _CLOSE.match(line.rstrip("\r\n"))
        if not found or found[2][0] != fence[0][0] or len(found[2]) < len(fence[0]):
            return fence
        return None if len(found[1]) <= fence[1] else fence
    found = _OPEN.match(line)
    if not found or (found[2][0] == "`" and "`" in line[found.end() :]):
        return None
    content = len(found[0]) - len(found[2]) if found[1] else None
    return found[2], 3 + (content or 0), content


def _walk(text: str) -> Iterator[tuple[int, str, bool, _Fence | None]]:
    """Yield (offset, line, outside, fence open after the line); outside is false on fence lines."""
    fence, offset = None, 0
    for line in _lines(text):
        if fence and fence[2] and _item_ended(fence[2], line):
            fence = None  # The list item ended: read the line as text.
        after = _fence_after(fence, line)
        yield offset, line, not fence and not after, after
        fence, offset = after, offset + len(line)


def _item_ended(content: int, line: str) -> bool:
    """Return whether line is not blank and sits left of the list item content."""
    line = line.expandtabs(4)
    return bool(line.strip()) and len(line) - len(line.lstrip(" ")) < content


def unfenced_lines(text: str) -> list[str]:
    """Return the lines outside every fenced code block, fence lines excluded."""
    return [line for _, line, outside, _ in _walk(text) if outside]


def _scan(text: str) -> tuple[list[int], list[int], bool]:
    """Return where BEGIN lines start, where END lines end, and whether a fence is left open."""
    begins, ends, rows = [], [], list(_walk(text))
    for offset, line, outside, _ in rows:
        mark = _marker(line.removeprefix("\ufeff") if offset == 0 else line)
        if outside and mark == BEGIN:
            begins.append(offset + (1 if offset == 0 and line.startswith("\ufeff") else 0))
        elif outside and mark == END:
            ends.append(offset + len(line))
    return begins, ends, bool(rows) and rows[-1][3] is not None and rows[-1][3][2] is None


def find_block(text: str, name: str) -> tuple[int, int] | None:
    """Return the span of the first marker line to the end of the last, None without a block."""
    begins, ends, _ = _scan(text)
    if not begins and not ends:
        return None
    if len(begins) != 1 or len(ends) != 1 or ends[0] <= begins[0]:
        msg = f"{name} has a broken keel block: it needs one {BEGIN} line, then one {END} line"
        raise KeelError(msg)
    return begins[0], ends[0]


def _eol(text: str) -> str:
    """Return the first line ending in the text, LF when it has none."""
    found = re.search(r"\r\n|\n|\r", text)
    return found[0] if found else "\n"


def put_block(text: str, body: str, name: str) -> str:
    """Return text with the block holding body: replaced where it is, else added at the end."""
    eol = _eol(text)
    inner = body.strip("\n").replace("\n", eol)
    block = f"{BEGIN}{eol}{inner}{eol}{END}{eol}"
    span = find_block(text, name)
    if span:
        return text[: span[0]] + block + text[span[1] :]
    if _scan(text)[2]:
        # A block added after a fence never closed would sit inside it and be lost.
        msg = f"{name} has a code fence that is never closed: close it, then run keel again"
        raise KeelError(msg)
    return text + eol + block if text else block


def strip_block(text: str, name: str) -> str:
    """Return text without the block. The EOL before it goes too, if the block ends the text."""
    span = find_block(text, name)
    if not span:
        return text
    head, tail = text[: span[0]], text[span[1] :]
    if head and not tail:
        head = head.removesuffix(_eol(text))
    return head + tail


def block_body(text: str, name: str) -> str | None:
    """Return what is between the markers, with LF line ends, or None when there is no block."""
    span = find_block(text, name)
    if not span:
        return None
    inner = "".join(_lines(text[span[0] : span[1]])[1:-1])
    return inner.replace("\r\n", "\n").removesuffix("\n")
