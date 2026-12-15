"""Team flow for git mode: sync with the team, then commit KB paths on a branch for review."""

import fnmatch
import os
import shutil
import subprocess
from pathlib import Path

from keel.errors import KeelError
from keel.guard import GENERATED
from keel.index import build_index
from keel.kb import Kb
from keel.lint import lint
from keel.text import conflict_marker_lines

KB_PATHS = ("kb", "raw", "evals", "registry.yaml")
# A path git leaves while another operation is open, and the operation's name.
IN_PROGRESS = {
    "rebase-merge": "rebase",
    "rebase-apply": "rebase",
    "REBASE_HEAD": "rebase",
    "CHERRY_PICK_HEAD": "cherry-pick",
    "REVERT_HEAD": "revert",
}


def _run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    git = shutil.which("git")
    if git is None:
        msg = "git not found. keel propose needs git"
        raise KeelError(msg)
    # Fail at once instead of waiting for a password nobody types.
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(
        [git, *args], cwd=cwd, capture_output=True, text=True, check=False, env=env
    )


def _git(cwd: Path, *args: str) -> str:
    out = _run(cwd, *args)
    if out.returncode != 0:
        msg = f"git {' '.join(args)}: {out.stderr.strip() or out.stdout.strip()}"
        raise KeelError(msg)
    return out.stdout


def _ok(cwd: Path, *args: str) -> bool:
    return _run(cwd, *args).returncode == 0


def _paths(cwd: Path, command: str, *args: str) -> list[str]:
    """Paths from a git command with -z, so spaces and accents arrive unchanged."""
    return [p for p in _git(cwd, command, "-z", *args).split("\0") if p]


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
    if not _git(kb.root, "status", "--porcelain", "-z", "--", *paths):
        msg = f"nothing to propose under {', '.join(paths)}"
        raise KeelError(msg)
    start = _git(kb.root, "branch", "--show-current").strip() or _git(kb.root, "rev-parse", "HEAD")
    _git(kb.root, "switch", "-c", branch)
    try:
        _git(kb.root, "add", "--", *paths)
        # Only KB paths: other files the user staged stay staged and out of this commit.
        body = ["-m", "\n".join(f"- {line}" for line in summary)] if summary else []
        _git(kb.root, "commit", "-q", "-m", message, *body, "--", *paths)
    except KeelError:
        # Both branches point at the same commit, so the changes come back along.
        _git(kb.root, "checkout", "-q", start.strip())
        _git(kb.root, "branch", "-q", "-D", branch)
        raise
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


def _require_origin(kb: Kb) -> None:
    remotes = _git(kb.root, "remote").split()
    if "origin" in remotes:
        return
    msg = "keel uses the remote named origin. "
    if remotes:
        msg += f"Rename yours: git remote rename {remotes[0]} origin"
    else:
        msg += "Add the team repository: git remote add origin <url>"
    raise KeelError(msg)


def _merging(kb: Kb) -> bool:
    return _ok(kb.root, "rev-parse", "-q", "--verify", "MERGE_HEAD")


def _operation(kb: Kb) -> str | None:
    """Name the rebase, cherry-pick, or revert that is open in this repository."""
    for name, operation in IN_PROGRESS.items():
        if (kb.root / _git(kb.root, "rev-parse", "--git-path", name).strip()).exists():
            return operation
    return None


def _binary(path: Path) -> bool:
    with path.open("rb") as f:
        return b"\0" in f.read(8000)


def _conflicts(kb: Kb) -> tuple[Path, list[str], list[str], list[str]]:
    """Unmerged paths from the repository top: generated files, text notes, and other files."""
    top = Path(_git(kb.root, "rev-parse", "--show-toplevel").strip())
    stages: dict[str, set[str]] = {}
    for entry in _paths(top, "ls-files", "-u"):
        info, path = entry.split("\t", 1)
        stages.setdefault(path, set()).add(info.split()[2])
    generated, notes, others = [], [], []
    for path, have in stages.items():
        rel = _show(kb, top, path)
        if any(fnmatch.fnmatch(rel, g) for g in GENERATED):
            generated.append(path)
        # Stage 2 is ours and 3 is theirs: a missing one means that side deleted the file.
        elif have >= {"2", "3"} and not ((top / path).is_file() and _binary(top / path)):
            notes.append(path)
        else:
            others.append(path)
    return top, generated, notes, others


def _show(kb: Kb, top: Path, path: str) -> str:
    """Show a path from the repository top relative to the KB folder."""
    return os.path.relpath(top / path, kb.root)


def _rebuild(kb: Kb) -> list[str]:
    """Rebuild the generated files and stage each one that changed; git may merge them wrongly."""
    build_index(kb)
    changed = _paths(kb.root, "diff", "--name-only", "--relative")
    generated = [p for p in changed if any(fnmatch.fnmatch(p, g) for g in GENERATED)]
    if generated:
        _git(kb.root, "add", "--", *generated)
    return generated


def _finish_merge(kb: Kb, top: Path, generated: list[str], resolved: list[str]) -> None:
    if resolved:  # -A also stages a file the user deleted to resolve the conflict
        _git(top, "add", "-A", "--", *resolved)
    _rebuild(kb)
    if generated:  # mark the conflicted ones resolved, now that keel index rewrote them
        _git(top, "add", "-A", "--", *generated)
    _git(kb.root, "commit", "-q", "--no-edit")


def sync_abort(kb: Kb) -> str:
    """Undo a sync that stopped on a conflict."""
    _require_git_mode(kb, "sync")
    if not _merging(kb):
        return "nothing to abort: no sync in progress"
    _git(kb.root, "merge", "--abort")
    return "sync aborted: your branch is back where it was"


def sync_continue(kb: Kb) -> str:
    """Finish a sync after the user fixed each conflicting file."""
    _require_git_mode(kb, "sync")
    if not _merging(kb):
        return "nothing to continue: no sync in progress"
    top, generated, notes, others = _conflicts(kb)
    stuck = [_show(kb, top, p) for p in others if (top / p).exists()]
    if stuck:
        raise KeelError("\n".join(["git cannot merge these files:", *_pick_side(stuck)]))
    # Every file the merge changes, also notes the user staged with the markers still in.
    changed = {*notes, *_paths(top, "diff", "--cached", "--name-only", "HEAD")} - {*generated}
    marked = []
    for path in sorted(changed):
        file = top / path
        if file.is_file() and not _binary(file):
            lines = conflict_marker_lines(file.read_text(encoding="utf-8", errors="replace"))
            marked += [f"{_show(kb, top, path)} (line {lines[0]})"] if lines else []
    if marked:
        msg = "these files still have conflict markers: " + ", ".join(marked)
        raise KeelError(msg)
    _finish_merge(kb, top, generated, notes + others)
    return f"sync done: {len(notes) + len(others)} files resolved by you"


def _pick_side(paths: list[str]) -> list[str]:
    return [
        *(f"  {p}" for p in paths),
        "Keep one side: git checkout --ours -- <path> (yours) or --theirs (the team's),",
        "then git add <path>. If one side deleted the file: git add <path> keeps it,",
        "git rm <path> deletes it.",
    ]


def _merged_away(kb: Kb, branch: str, team: str, pushed: str | None) -> bool:
    """Tell if a pushed proposal branch is done and holds no new commits."""
    if not _ok(kb.root, "config", f"branch.{branch}.merge"):
        return False  # never pushed: a branch of local work
    if _ok(kb.root, "merge-base", "--is-ancestor", "HEAD", team):
        return True
    # A squash merge leaves no ancestor; GitHub then deletes the branch, and fetch --prune notices.
    gone = not _ok(kb.root, "rev-parse", "-q", "--verify", f"refs/remotes/origin/{branch}")
    return gone and pushed == _git(kb.root, "rev-parse", "HEAD").strip()


def _fetch(kb: Kb, branch: str) -> tuple[str, list[str]]:
    """Fetch origin, leave a merged proposal branch; return the team branch and what happened."""
    remote = f"refs/remotes/origin/{branch}"
    # The pushed commit before fetch --prune deletes it, to spot local commits made after it.
    pushed = _run(kb.root, "rev-parse", "-q", "--verify", remote).stdout.strip() or None
    _git(kb.root, "fetch", "-q", "--prune", "origin")
    team = _team_branch(kb)
    main = team.split("/", 1)[1]
    if branch not in {"", main} and _merged_away(kb, branch, team, pushed):
        _git(kb.root, "switch", "-q", main)
        return team, [f"{branch} is merged or closed: switched to {main}. {branch} still exists"]
    if pushed and not _ok(kb.root, "rev-parse", "-q", "--verify", remote):
        why = f"{branch} was deleted on origin but has commits that were never pushed"
        return team, [f"{why}: staying on {branch}. Push them, or switch to {main} yourself"]
    return team, []


def _conflict_report(
    kb: Kb, team: str, top: Path, notes: list[str], others: list[str]
) -> list[str]:
    lines = [f"conflict with {team} in {len(notes) + len(others)} files:"]
    if notes:
        lines += [f"  {_show(kb, top, p)}" for p in notes]
        lines += ["Each of these notes holds both versions, between <<<<<<< and >>>>>>>."]
        lines += ["Ask the owner which is right and keep one version."]
    if others:
        lines += ["git cannot merge these files line by line (binary, or deleted on one side):"]
        lines += _pick_side([_show(kb, top, p) for p in others])
    return [*lines, "Then run: keel sync --continue", "To stop and go back: keel sync --abort"]


def sync(kb: Kb) -> list[str]:
    """Merge the team's latest KB into this branch; rebuild generated files on a conflict."""
    _require_git_mode(kb, "sync")
    if _merging(kb):
        msg = "a sync is in progress. Fix the notes, then keel sync --continue, or --abort"
        raise KeelError(msg)
    if operation := _operation(kb):
        msg = f"a git {operation} is in progress: finish or abort the git {operation} first"
        raise KeelError(msg)
    # Only the KB folder: code changes next to a KB in a bigger repository do not block.
    if _git(kb.root, "status", "--porcelain", "--untracked-files=no", "--", ".").strip():
        msg = "you have changes that are not committed. Run keel propose first, then keel sync"
        raise KeelError(msg)
    _require_identity(kb)
    _require_origin(kb)
    team, messages = _fetch(kb, _git(kb.root, "branch", "--show-current").strip())
    before = _git(kb.root, "rev-parse", "HEAD").strip()
    merge = _run(kb.root, "merge", "--no-edit", "-q", team)
    if merge.returncode == 0:
        # Git can merge a generated file line by line into a wrong index: fix it in the merge.
        if _rebuild(kb) and _ok(kb.root, "rev-parse", "-q", "--verify", "HEAD^2"):
            _git(kb.root, "commit", "-q", "--amend", "--no-edit")
        new = _git(kb.root, "rev-list", "--count", f"{before}..HEAD").strip()
        done = "already up to date" if new == "0" else f"sync done: {new} new commits from {team}"
        return [*messages, done]
    if not _merging(kb):  # git refused to start, for example an untracked file in the way
        msg = f"git merge {team}: {merge.stderr.strip() or merge.stdout.strip()}"
        raise KeelError(msg)
    top, generated, notes, others = _conflicts(kb)
    if not notes and not others:
        _finish_merge(kb, top, generated, [])
        return [*messages, f"sync done: merged {team}, rebuilt {len(generated)} generated files"]
    return _conflict_report(kb, team, top, notes, others)
