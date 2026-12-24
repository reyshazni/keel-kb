"""The keel command, run in this process."""

import contextlib
import io

from keel import cli


def keel(*argv: str) -> tuple[int, str]:
    """Run keel with these arguments, return (exit code, stdout + stderr)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()
