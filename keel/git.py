"""Run git for the git-mode commands, and the checks they share before git changes anything."""

import os
import shutil
import subprocess
from pathlib import Path

from keel.errors import KeelError
from keel.kb import Kb

# A path git leaves while an operation is open, and the operation's name.
IN_PROGRESS = {
    "rebase-merge": "rebase",
    "rebase-apply": "rebase",
    "REBASE_HEAD": "rebase",
    "CHERRY_PICK_HEAD": "cherry-pick",
    "REVERT_HEAD": "revert",
}


def run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    git = shutil.which("git")
    if git is None:
        msg = "git not found. keel propose needs git"
        raise KeelError(msg)
    # Fail at once instead of waiting for a password nobody types.
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(
        [git, *args], cwd=cwd, capture_output=True, text=True, check=False, env=env
    )


def output(cwd: Path, *args: str) -> str:
    """Return what git prints, or raise KeelError with git's message when it fails."""
    out = run(cwd, *args)
    if out.returncode != 0:
        msg = f"git {' '.join(args)}: {out.stderr.strip() or out.stdout.strip()}"
        raise KeelError(msg)
    return out.stdout


def succeeds(cwd: Path, *args: str) -> bool:
    return run(cwd, *args).returncode == 0


def paths(cwd: Path, command: str, *args: str) -> list[str]:
    """Paths from a git command with -z, so spaces and accents arrive unchanged."""
    return [p for p in output(cwd, command, "-z", *args).split("\0") if p]


def head(cwd: Path) -> str:
    return output(cwd, "rev-parse", "HEAD").strip()


def current_branch(cwd: Path) -> str:
    """Return the checked-out branch, or an empty string on a detached HEAD."""
    return output(cwd, "branch", "--show-current").strip()


def has_uncommitted(cwd: Path) -> bool:
    """Tell if tracked files below cwd have changes that are not committed."""
    return bool(output(cwd, "status", "--porcelain", "--untracked-files=no", "--", ".").strip())


def open_operation(cwd: Path) -> str | None:
    """Name the rebase, cherry-pick, or revert that is open in this repository."""
    for name, operation in IN_PROGRESS.items():
        if (cwd / output(cwd, "rev-parse", "--git-path", name).strip()).exists():
            return operation
    return None


def remotes(cwd: Path) -> list[str]:
    return output(cwd, "remote").split()


def require_git_mode(kb: Kb, command: str) -> None:
    if kb.config.mode != "git":
        msg = f"keel {command} works in mode: git. In mode: local, changes are saved directly"
        raise KeelError(msg)


def require_identity(kb: Kb) -> None:
    """Fail before git starts, so a commit that git refuses never leaves work half done."""
    # git var fails exactly when git commit would: no name or email from config or environment.
    for ident in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        try:
            output(kb.root, "var", ident)
        except KeelError:
            msg = (
                "git does not know who you are (no user.name or user.email). Run once:\n"
                '  git config --global user.name "Your Name"\n'
                '  git config --global user.email "you@example.com"'
            )
            raise KeelError(msg) from None


def team_branch(kb: Kb) -> str:
    """Return the branch the team merges into: origin/HEAD, else origin/main or origin/master."""
    for ref in ("origin/HEAD", "origin/main", "origin/master"):
        try:
            return output(kb.root, "rev-parse", "--abbrev-ref", ref).strip()
        except KeelError:
            continue
    msg = "no origin/main to sync with. Add the team repository: git remote add origin <url>"
    raise KeelError(msg)
