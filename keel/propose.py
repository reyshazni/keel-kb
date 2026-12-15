"""Team flow for git mode: sync with the team, then commit KB paths on a branch for review."""

import fnmatch
import shutil
import subprocess
from pathlib import Path

from keel.errors import KeelError
from keel.guard import GENERATED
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


def _require_git_mode(kb: Kb, command: str) -> None:
    if kb.config.mode != "git":
        msg = f"keel {command} works in mode: git. In mode: local, changes are saved directly"
        raise KeelError(msg)


def _require_identity(kb: Kb) -> None:
    """Fail before git starts, so a commit that git refuses never leaves work half done."""
    # git var fails exactly when git commit would: no name or email from config or environment.
    for ident in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        try:
            _git(kb.root, "var", ident)
        except KeelError:
            msg = (
                "git does not know who you are (no user.name or user.email). Run once:\n"
                '  git config --global user.name "Your Name"\n'
                '  git config --global user.email "you@example.com"'
            )
            raise KeelError(msg) from None


def propose(kb: Kb, branch: str, message: str, summary: list[str] | None = None) -> str:
    """Index, lint, then commit KB paths on a new branch; return the commit summary."""
    _require_git_mode(kb, "propose")
    build_index(kb)
    findings = lint(kb)
    if findings.errors:
        msg = f"lint has {len(findings.errors)} errors. Fix them first: keel lint"
        raise KeelError(msg)
    _require_identity(kb)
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


def _team_branch(kb: Kb) -> str:
    """Return the branch the team merges into: origin/HEAD, else origin/main or origin/master."""
    for ref in ("origin/HEAD", "origin/main", "origin/master"):
        try:
            return _git(kb.root, "rev-parse", "--abbrev-ref", ref).strip()
        except KeelError:
            continue
    msg = "no origin/main to sync with. Add the team repository: git remote add origin <url>"
    raise KeelError(msg)


def _merging(kb: Kb) -> bool:
    git = shutil.which("git") or "git"
    check = [git, "rev-parse", "-q", "--verify", "MERGE_HEAD"]
    return subprocess.run(check, cwd=kb.root, capture_output=True, check=False).returncode == 0


def _conflicts(kb: Kb) -> tuple[list[str], list[str]]:
    """Unmerged paths in the KB, split into generated files (keel index rebuilds them) and notes."""
    paths = _git(kb.root, "diff", "--name-only", "--relative", "--diff-filter=U").split()
    generated = [p for p in paths if any(fnmatch.fnmatch(p, g) for g in GENERATED)]
    return generated, [p for p in paths if p not in generated]


def _rebuild(kb: Kb) -> list[str]:
    """Rebuild the generated files and stage each one that changed; git may merge them wrongly."""
    build_index(kb)
    changed = _git(kb.root, "diff", "--name-only", "--relative").split()
    generated = [p for p in changed if any(fnmatch.fnmatch(p, g) for g in GENERATED)]
    if generated:
        _git(kb.root, "add", "--", *generated)
    return generated


def _finish_merge(kb: Kb, generated: list[str], notes: list[str]) -> None:
    if notes:
        _git(kb.root, "add", "--", *notes)
    _rebuild(kb)
    if generated:  # mark the conflicted ones resolved, now that keel index rewrote them
        _git(kb.root, "add", "--", *generated)
    _git(kb.root, "commit", "-q", "--no-edit")


def sync_abort(kb: Kb) -> str:
    """Undo a sync that stopped on a conflict."""
    _require_git_mode(kb, "sync")
    if not _merging(kb):
        return "nothing to abort: no sync in progress"
    _git(kb.root, "merge", "--abort")
    return "sync aborted: your branch is back where it was"


def sync_continue(kb: Kb) -> str:
    """Finish a sync after the user fixed each conflicting note."""
    _require_git_mode(kb, "sync")
    if not _merging(kb):
        return "nothing to continue: no sync in progress"
    generated, notes = _conflicts(kb)
    marked = [p for p in notes if "<<<<<<<" in (kb.root / p).read_text(errors="replace")]
    if marked:
        msg = "these notes still have conflict markers: " + ", ".join(marked)
        raise KeelError(msg)
    _finish_merge(kb, generated, notes)
    return f"sync done: {len(notes)} notes resolved by you"


def _merged_away(kb: Kb, branch: str, team: str) -> bool:
    """Tell if a proposal branch is done: in the team branch, or its pushed copy was deleted."""
    git = shutil.which("git") or "git"
    contained = [git, "merge-base", "--is-ancestor", "HEAD", team]
    if subprocess.run(contained, cwd=kb.root, capture_output=True, check=False).returncode == 0:
        return True
    # A squash merge leaves no ancestor; GitHub then deletes the branch, and fetch --prune notices.
    pushed = [git, "config", f"branch.{branch}.merge"]
    remote = [git, "rev-parse", "-q", "--verify", f"refs/remotes/origin/{branch}"]
    was_pushed = subprocess.run(pushed, cwd=kb.root, capture_output=True, check=False)
    still_there = subprocess.run(remote, cwd=kb.root, capture_output=True, check=False)
    return was_pushed.returncode == 0 and still_there.returncode != 0


def sync(kb: Kb) -> list[str]:
    """Merge the team's latest KB into this branch; rebuild generated files on a conflict."""
    _require_git_mode(kb, "sync")
    if _merging(kb):
        msg = "a sync is in progress. Fix the notes, then keel sync --continue, or --abort"
        raise KeelError(msg)
    if _git(kb.root, "status", "--porcelain", "--untracked-files=no").strip():
        msg = "you have changes that are not committed. Run keel propose first, then keel sync"
        raise KeelError(msg)
    _require_identity(kb)
    _git(kb.root, "fetch", "-q", "--prune", "origin")
    team = _team_branch(kb)
    git = shutil.which("git") or "git"
    messages = []
    branch, main = _git(kb.root, "branch", "--show-current").strip(), team.split("/", 1)[1]
    if branch not in {"", main} and _merged_away(kb, branch, team):
        _git(kb.root, "switch", "-q", main)
        messages.append(f"{branch} is merged or closed: switched to {main}. {branch} still exists")
    before = _git(kb.root, "rev-parse", "HEAD").strip()
    merge = [git, "merge", "--no-edit", "-q", team]
    if subprocess.run(merge, cwd=kb.root, capture_output=True, check=False).returncode == 0:
        second_parent = [git, "rev-parse", "-q", "--verify", "HEAD^2"]
        merged = subprocess.run(second_parent, cwd=kb.root, capture_output=True, check=False)
        # Git can merge a generated file line by line into a wrong index: fix it in the merge.
        if _rebuild(kb) and merged.returncode == 0:
            _git(kb.root, "commit", "-q", "--amend", "--no-edit")
        new = _git(kb.root, "rev-list", "--count", f"{before}..HEAD").strip()
        done = "already up to date" if new == "0" else f"sync done: {new} new commits from {team}"
        return [*messages, done]
    generated, notes = _conflicts(kb)
    if not notes:
        _finish_merge(kb, generated, [])
        return [*messages, f"sync done: merged {team}, rebuilt {len(generated)} generated files"]
    return [
        f"conflict with {team} in {len(notes)} notes:",
        *(f"  {p}" for p in notes),
        "Each note holds both versions, between <<<<<<< and >>>>>>>.",
        "Ask the owner which is right, keep one version, then run: keel sync --continue",
        "To stop and go back: keel sync --abort",
    ]
