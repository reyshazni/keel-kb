"""Read and write a user's file without losing bytes, its mode, or its link."""

import contextlib
import os
import tempfile
from pathlib import Path

from keel.errors import KeelError

# Bytes that are not UTF-8 survive a read and a write unchanged.
_ENC = {"encoding": "utf-8", "errors": "surrogateescape"}


def read_text(path: Path) -> str:
    """Return the file's text with its line endings as they are, or "" when it is missing."""
    return path.read_bytes().decode(**_ENC) if path.is_file() else ""


def _mode(target: Path) -> int:
    if target.exists():
        return target.stat().st_mode & 0o7777
    umask = os.umask(0)
    os.umask(umask)
    return 0o666 & ~umask


def write_text(path: Path, text: str) -> None:
    """Replace the file in one step. A link stays a link and its target changes. Mode is kept."""
    target = path.resolve()
    temp = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        mode = _mode(target)
        fd, temp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.keel-")
        with os.fdopen(fd, "wb") as handle:
            handle.write(text.encode(**_ENC))
        Path(temp).chmod(mode)
        Path(temp).replace(target)
    except BaseException as err:
        if temp:
            with contextlib.suppress(OSError):
                Path(temp).unlink()
        if not isinstance(err, OSError):
            raise
        msg = f"cannot write {path}: {err.strerror or err}. The file is unchanged"
        raise KeelError(msg) from err


def backup(path: Path, day: str) -> Path:
    """Copy the file to <name>.keel-backup-<day>, with -2, -3 when taken. Never overwrite."""
    stem = f"{path.name}.keel-backup-{day}"
    data, mode = path.read_bytes(), path.stat().st_mode & 0o7777
    for n in range(1, 1000):
        dest = path.with_name(stem if n == 1 else f"{stem}-{n}")
        try:
            fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        Path(dest).chmod(mode)
        return dest
    msg = f"cannot back up {path}: 999 backups exist for today"
    raise KeelError(msg)
