"""Terminal messages and prompts, in the same look as the cli-ui.sh shell library."""

import os
import sys
from typing import TextIO

_CODES = {"ok": "32", "err": "31", "warn": "33", "run": "36", "dim": "2", "bold": "1"}


def _paint(stream: TextIO, tone: str, text: str) -> str:
    """Color text when the stream is a terminal, NO_COLOR is unset, and TERM is not dumb."""
    plain = not stream.isatty() or "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb"
    return text if plain or not text else f"\033[{_CODES[tone]}m{text}\033[0m"


def interactive() -> bool:
    return sys.stdin.isatty() and sys.stderr.isatty()


def header(title: str, subtitle: str = "") -> None:
    out = sys.stdout
    print(f"{_paint(out, 'bold', title)}  {_paint(out, 'dim', subtitle)}".rstrip() + "\n")


def info(msg: str) -> None:
    print(f"{_paint(sys.stdout, 'dim', '•')} {msg}")


def ok(msg: str, detail: str = "") -> None:
    out = sys.stdout
    line = f"{_paint(out, 'ok', '✓')} {_paint(out, 'bold', msg)}  {_paint(out, 'dim', detail)}"
    print(line.rstrip())


def warn(msg: str) -> None:
    print(f"{_paint(sys.stderr, 'warn', '!')} {msg}", file=sys.stderr)


def err(msg: str, detail: str = "") -> None:
    out = sys.stderr
    print(f"{_paint(out, 'err', '✗')} {_paint(out, 'bold', msg)}  {detail}".rstrip(), file=out)


def _ask(question: str, hint: str) -> str:
    """Prompt on stderr and read one line; without a terminal, return an empty answer."""
    if not interactive():
        return ""
    out = sys.stderr
    out.write(f"{_paint(out, 'run', '?')} {question} {_paint(out, 'dim', hint)} ")
    out.flush()
    try:
        return input().strip()
    except EOFError:
        return ""


def _item(pick: str, items: tuple[str, ...]) -> str:
    """Return the item a 1-based number names, or the pick itself as a name."""
    return items[int(pick) - 1] if pick.isdigit() and 0 < int(pick) <= len(items) else pick


def _list(items: tuple[str, ...], chosen: tuple[str, ...] = ()) -> None:
    """Print the numbered items on stderr, with a check mark on each chosen one."""
    for i, item in enumerate(items, 1):
        mark = _paint(sys.stderr, "ok", "✓") if item in chosen else " "
        print(f"  {mark} {i}. {item}", file=sys.stderr)


def choose_many(question: str, items: tuple[str, ...], chosen: tuple[str, ...]) -> tuple[str, ...]:
    """Pick items by number or name, for example 1,3; Enter keeps the defaults."""
    if not interactive():
        return chosen
    _list(items, chosen)
    while reply := _ask(question, "[numbers, Enter keeps ✓]"):
        names = {_item(pick, items) for pick in reply.replace(" ", ",").split(",") if pick}
        if names <= set(items):
            return tuple(item for item in items if item in names)
        warn(f"Type numbers from 1 to {len(items)}, for example 1,3")
    return chosen


def choose(question: str, items: tuple[str, ...], default: str) -> str:
    """Pick one item by number or name; Enter keeps the default."""
    if not interactive():
        return default
    _list(items)
    while reply := _ask(question, f"[{default}]"):
        if (name := _item(reply, items)) in items:
            return name
        warn(f"Type a number from 1 to {len(items)}")
    return default
