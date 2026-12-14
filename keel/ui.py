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
    err_ = sys.stderr
    print(f"{_paint(err_, 'err', '✗')} {_paint(err_, 'bold', msg)}  {detail}".rstrip(), file=err_)


def _ask(question: str, hint: str) -> str:
    """Prompt on stderr and read one line; without a terminal, return an empty answer."""
    if not interactive():
        return ""
    err_ = sys.stderr
    err_.write(f"{_paint(err_, 'run', '?')} {question} {_paint(err_, 'dim', hint)} ")
    err_.flush()
    try:
        return input().strip()
    except EOFError:
        return ""


def confirm(question: str, *, default: bool = False) -> bool:
    reply = _ask(question, "[Y/n]" if default else "[y/N]")
    return reply.lower().startswith("y") if reply else default


def ask(question: str, default: str = "") -> str:
    return _ask(question, f"[{default}]" if default else "") or default


def choose_many(question: str, items: tuple[str, ...], chosen: tuple[str, ...]) -> tuple[str, ...]:
    """Pick items by number or name, for example 1,3; Enter keeps the defaults."""
    if not interactive():
        return chosen
    for i, item in enumerate(items, 1):
        mark = _paint(sys.stderr, "ok", "✓") if item in chosen else " "
        print(f"  {mark} {i}. {item}", file=sys.stderr)
    while True:
        reply = _ask(question, "[numbers, Enter keeps ✓]")
        if not reply:
            return chosen
        picks = {p for p in reply.replace(" ", ",").split(",") if p}
        names = {
            items[int(p) - 1] if p.isdigit() and 0 < int(p) <= len(items) else p for p in picks
        }
        if names <= set(items):
            return tuple(item for item in items if item in names)
        warn(f"Type numbers from 1 to {len(items)}, for example 1,3")


def choose(question: str, items: tuple[str, ...], default: str) -> str:
    """Pick one item by number or name; Enter keeps the default."""
    if not interactive():
        return default
    for i, item in enumerate(items, 1):
        print(f"    {i}. {item}", file=sys.stderr)
    while True:
        reply = _ask(question, f"[{default}]")
        if not reply:
            return default
        if reply in items:
            return reply
        if reply.isdigit() and 1 <= int(reply) <= len(items):
            return items[int(reply) - 1]
        warn(f"Type a number from 1 to {len(items)}")
