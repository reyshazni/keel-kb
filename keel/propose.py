"""Team flow for git mode: commit only KB paths on a new branch, ready for a pull request."""

import shutil
import subprocess
from pathlib import Path

from keel.errors import KeelError
from keel.index import build_index
from keel.kb import Kb
from keel.lint import lint

KB_PATHS = ("kb", "raw", "evals", "registry.yaml")


def _git(cwd: Path, *args: str) -> str:
    git = shutil.which("git")
    if git is None:
        msg = "git not found. keel propose needs git"
        raise KeelError(msg)
    out = subprocess.run([git, *args], cwd=cwd, capture_output=True, text=True, check=False)
    if out.returncode != 0:
        msg = f"git {' '.join(args)}: {out.stderr.strip() or out.stdout.strip()}"
        raise KeelError(msg)
    return out.stdout


def propose(kb: Kb, branch: str, message: str, summary: list[str] | None = None) -> str:
    """Index, lint, then commit KB paths on a new branch; return the commit summary."""
    if kb.config.mode != "git":
        msg = "keel propose works in mode: git. In mode: local, changes are saved directly"
        raise KeelError(msg)
    build_index(kb)
    findings = lint(kb)
    if findings.errors:
        msg = f"lint has {len(findings.errors)} errors. Fix them first: keel lint"
        raise KeelError(msg)
    # Check before the new branch exists, so a failed commit never leaves the user on it.
    for key in ("user.name", "user.email"):
        try:
            _git(kb.root, "config", key)
        except KeelError:
            msg = (
                f"git does not know who you are ({key} is not set). Run once:\n"
                '  git config --global user.name "Your Name"\n'
                '  git config --global user.email "you@example.com"'
            )
            raise KeelError(msg) from None
    paths = [p for p in KB_PATHS if (kb.root / p).exists()]
    _git(kb.root, "switch", "-c", branch)
    _git(kb.root, "add", "--", *paths)
    if not _git(kb.root, "diff", "--cached", "--name-only").strip():
        msg = f"nothing to propose under {', '.join(paths)}"
        raise KeelError(msg)
    # Only KB paths: other files the user staged stay staged and out of this commit.
    body = ["-m", "\n".join(f"- {line}" for line in summary)] if summary else []
    _git(kb.root, "commit", "-q", "-m", message, *body, "--", *paths)
    return _git(kb.root, "show", "--stat", "--format=%h %B", "HEAD")
