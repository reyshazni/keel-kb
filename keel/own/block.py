"""The block keel owns in a user's Markdown file. Every other byte is the user's."""

import re

from keel.errors import KeelError

BEGIN = "<!-- BEGIN:keel -->"
END = "<!-- END:keel -->"
_FENCE = re.compile(r"^ {0,3}(```|~~~)")


def find_block(text: str, name: str) -> tuple[int, int] | None:
    """Return the span of the block, from its first marker line to the end of its last one.

    A marker counts only alone on its line and outside a fenced code block. One marker
    missing, or two blocks, raises KeelError naming the file.
    """
    begins, ends, fenced, offset = [], [], False, 0
    for line in text.splitlines(keepends=True):
        if _FENCE.match(line):
            fenced = not fenced
        elif not fenced and line.strip() == BEGIN:
            begins.append(offset)
        elif not fenced and line.strip() == END:
            ends.append(offset + len(line))
        offset += len(line)
    if not begins and not ends:
        return None
    if len(begins) != 1 or len(ends) != 1 or ends[0] <= begins[0]:
        msg = f"{name} has a broken keel block: it needs one {BEGIN} line, then one {END} line"
        raise KeelError(msg)
    return begins[0], ends[0]


def _eol(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def put_block(text: str, body: str, name: str) -> str:
    """Return text with the block holding body: replaced where it is, else added at the end."""
    eol = _eol(text)
    inner = body.strip("\n").replace("\n", eol)
    block = f"{BEGIN}{eol}{inner}{eol}{END}{eol}"
    span = find_block(text, name)
    if span:
        return text[: span[0]] + block + text[span[1] :]
    return text + eol + block if text else block


def strip_block(text: str, name: str) -> str:
    """Return text without the block. The one EOL before it goes too, when the block ends the text."""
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
    inner = "".join(text[span[0] : span[1]].splitlines(keepends=True)[1:-1])
    return inner.replace("\r\n", "\n").removesuffix("\n")
