"""The block keel owns in a user's Markdown file. Every other byte is the user's."""

import re

from keel.errors import KeelError

BEGIN = "<!-- BEGIN:keel -->"
END = "<!-- END:keel -->"
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_LINE = re.compile(r"[^\r\n]*(?:\r\n|\n|\r|$)")


def _lines(text: str) -> list[str]:
    """Split on CR, LF, and CRLF only. str.splitlines also splits on U+2028 and others."""
    return [m.group() for m in _LINE.finditer(text) if m.group()]


def _marker(line: str) -> str:
    return line.strip("\r\n").strip(" \t")


def _fence_after(fence: str, line: str) -> str:
    """Return the open fence once line is read: "" when none is open."""
    found = _FENCE.match(line)
    if not found:
        return fence
    mark, rest = found[1], line[found.end() :]
    if fence:
        closes = mark[0] == fence[0] and len(mark) >= len(fence) and not rest.strip()
        return "" if closes else fence
    return "" if mark[0] == "`" and "`" in rest else mark


def _scan(text: str) -> tuple[list[int], list[int], str]:
    """Return where BEGIN lines start, where END lines end, and the fence left open."""
    begins, ends, fence, offset = [], [], "", 0
    for i, line in enumerate(_lines(text)):
        was_fenced = fence
        fence = _fence_after(fence, line)
        mark = _marker(line.removeprefix("\ufeff") if i == 0 else line)
        if not was_fenced and not fence:
            if mark == BEGIN:
                begins.append(offset + (1 if i == 0 and line.startswith("\ufeff") else 0))
            elif mark == END:
                ends.append(offset + len(line))
        offset += len(line)
    return begins, ends, fence


def find_block(text: str, name: str) -> tuple[int, int] | None:
    """Return the span of the block, from its first marker line to the end of its last one.

    A marker counts only alone on its line (spaces and tabs aside) and outside a fenced code
    block. One marker missing or two blocks raises KeelError naming the file. A fence never
    closed hides what it holds, so a block before it is found and the text after it is not.
    """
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
