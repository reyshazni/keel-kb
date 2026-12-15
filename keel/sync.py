"""keel sync: merge the team's latest KB into this branch, and rebuild generated files."""

import fnmatch
import os
from pathlib import Path
from typing import NamedTuple

from keel import git
from keel.errors import KeelError
from keel.guard import GENERATED
from keel.index import build_index
from keel.kb import Kb
from keel.text import conflict_marker_lines

# A path git leaves while another operation is open, and the operation's name.
IN_PROGRESS = {
    "rebase-merge": "rebase",
    "rebase-apply": "rebase",
    "REBASE_HEAD": "rebase",
    "CHERRY_PICK_HEAD": "cherry-pick",
    "REVERT_HEAD": "revert",
}
# Bytes git reads to tell a binary file, which has a NUL among them.
BINARY_PROBE_BYTES = 8000


class SyncResult(NamedTuple):
    """What keel sync did, and whether it stopped on a conflict the user must fix."""

    lines: list[str]
    stopped: bool = False


class Conflicts(NamedTuple):
    """Unmerged paths, relative to the repository top."""

    top: Path
    generated: list[str]
    notes: list[str]
    others: list[str]


def sync(kb: Kb) -> SyncResult:
    """Merge the team's latest KB into this branch; rebuild generated files on a conflict."""
    _require_ready(kb)
    team, messages = _fetch(kb, git.current_branch(kb.root))
    before = git.head(kb.root)
    merge = git.run(kb.root, "merge", "--no-edit", "-q", team)
    if merge.returncode == 0:
        return SyncResult([*messages, _after_clean_merge(kb, team, before)])
    if not _merging(kb):  # git refused to start, for example an untracked file in the way
        msg = f"git merge {team}: {merge.stderr.strip() or merge.stdout.strip()}"
        raise KeelError(msg)
    conflicts = _conflicts(kb)
    if conflicts.notes or conflicts.others:
        return SyncResult([*messages, *_conflict_report(kb, team, conflicts)], stopped=True)
    _finish_merge(kb, conflicts.top, conflicts.generated, [])
    rebuilt = len(conflicts.generated)
    return SyncResult([*messages, f"sync done: merged {team}, rebuilt {rebuilt} generated files"])


def sync_continue(kb: Kb) -> str:
    """Finish a sync after the user fixed each conflicting file."""
    git.require_git_mode(kb, "sync")
    if not _merging(kb):
        return "nothing to continue: no sync in progress"
    conflicts = _conflicts(kb)
    _require_resolved(kb, conflicts)
    resolved = conflicts.notes + conflicts.others
    _finish_merge(kb, conflicts.top, conflicts.generated, resolved)
    return f"sync done: {len(resolved)} files resolved by you"


def sync_abort(kb: Kb) -> str:
    """Undo a sync that stopped on a conflict."""
    git.require_git_mode(kb, "sync")
    if not _merging(kb):
        return "nothing to abort: no sync in progress"
    git.output(kb.root, "merge", "--abort")
    return "sync aborted: your branch is back where it was"


def _require_ready(kb: Kb) -> None:
    """Refuse to sync over an open merge or git operation, or uncommitted KB changes."""
    git.require_git_mode(kb, "sync")
    if _merging(kb):
        msg = "a sync is in progress. Fix the notes, then keel sync --continue, or --abort"
        raise KeelError(msg)
    if operation := _operation(kb):
        msg = f"a git {operation} is in progress: finish or abort the git {operation} first"
        raise KeelError(msg)
    # Only the KB folder: code changes next to a KB in a bigger repository do not block.
    if git.has_uncommitted(kb.root):
        msg = "you have changes that are not committed. Run keel propose first, then keel sync"
        raise KeelError(msg)
    git.require_identity(kb)
    _require_origin(kb)


def _require_origin(kb: Kb) -> None:
    remotes = git.remotes(kb.root)
    if "origin" in remotes:
        return
    msg = "keel uses the remote named origin. "
    if remotes:
        msg += f"Rename yours: git remote rename {remotes[0]} origin"
    else:
        msg += "Add the team repository: git remote add origin <url>"
    raise KeelError(msg)


def _ref_exists(cwd: Path, ref: str) -> bool:
    return git.succeeds(cwd, "rev-parse", "-q", "--verify", ref)


def _merging(kb: Kb) -> bool:
    return _ref_exists(kb.root, "MERGE_HEAD")


def _operation(kb: Kb) -> str | None:
    """Name the rebase, cherry-pick, or revert that is open in this repository."""
    for name, operation in IN_PROGRESS.items():
        if (kb.root / git.output(kb.root, "rev-parse", "--git-path", name).strip()).exists():
            return operation
    return None


def _fetch(kb: Kb, branch: str) -> tuple[str, list[str]]:
    """Fetch origin, leave a merged proposal branch; return the team branch and what happened."""
    remote = f"refs/remotes/origin/{branch}"
    # The pushed commit before fetch --prune deletes it, to spot local commits made after it.
    pushed = git.run(kb.root, "rev-parse", "-q", "--verify", remote).stdout.strip() or None
    git.output(kb.root, "fetch", "-q", "--prune", "origin")
    team = git.team_branch(kb)
    main = team.split("/", 1)[1]
    if branch not in {"", main} and _merged_away(kb, branch, team, pushed):
        git.output(kb.root, "switch", "-q", main)
        return team, [f"{branch} is merged or closed: switched to {main}. {branch} still exists"]
    if pushed and not _ref_exists(kb.root, remote):
        why = f"{branch} was deleted on origin but has commits that were never pushed"
        return team, [f"{why}: staying on {branch}. Push them, or switch to {main} yourself"]
    return team, []


def _merged_away(kb: Kb, branch: str, team: str, pushed: str | None) -> bool:
    """Tell if a pushed proposal branch is done and holds no new commits."""
    if not git.succeeds(kb.root, "config", f"branch.{branch}.merge"):
        return False  # never pushed: a branch of local work
    if git.succeeds(kb.root, "merge-base", "--is-ancestor", "HEAD", team):
        return True
    # A squash merge leaves no ancestor; GitHub then deletes the branch, and fetch --prune notices.
    gone = not _ref_exists(kb.root, f"refs/remotes/origin/{branch}")
    return gone and pushed == git.head(kb.root)


def _after_clean_merge(kb: Kb, team: str, before: str) -> str:
    """Fix generated files inside the merge commit, then say how many commits came in."""
    # Git can merge a generated file line by line into a wrong index: fix it in the merge.
    if _rebuild(kb) and _ref_exists(kb.root, "HEAD^2"):
        git.output(kb.root, "commit", "-q", "--amend", "--no-edit")
    new = git.output(kb.root, "rev-list", "--count", f"{before}..HEAD").strip()
    return "already up to date" if new == "0" else f"sync done: {new} new commits from {team}"


def _is_generated(rel: str) -> bool:
    return any(fnmatch.fnmatch(rel, g) for g in GENERATED)


def _binary(path: Path) -> bool:
    with path.open("rb") as f:
        return b"\0" in f.read(BINARY_PROBE_BYTES)


def _relative(kb: Kb, top: Path, path: str) -> str:
    """Show a path from the repository top relative to the KB folder."""
    return os.path.relpath(top / path, kb.root)


def _conflicts(kb: Kb) -> Conflicts:
    """Sort unmerged paths into generated files, text notes, and other files."""
    top = Path(git.output(kb.root, "rev-parse", "--show-toplevel").strip())
    generated, notes, others = [], [], []
    for path, have in _unmerged_stages(top).items():
        if _is_generated(_relative(kb, top, path)):
            generated.append(path)
        # Stage 2 is ours and 3 is theirs: a missing one means that side deleted the file.
        elif have >= {"2", "3"} and not ((top / path).is_file() and _binary(top / path)):
            notes.append(path)
        else:
            others.append(path)
    return Conflicts(top, generated, notes, others)


def _unmerged_stages(top: Path) -> dict[str, set[str]]:
    """Return each unmerged path with the merge stages git holds for it."""
    stages: dict[str, set[str]] = {}
    for entry in git.paths(top, "ls-files", "-u"):
        info, path = entry.split("\t", 1)
        stages.setdefault(path, set()).add(info.split()[2])
    return stages


def _require_resolved(kb: Kb, conflicts: Conflicts) -> None:
    """Refuse to finish while a file is unmerged or still holds conflict markers."""
    top = conflicts.top
    stuck = [_relative(kb, top, p) for p in conflicts.others if (top / p).exists()]
    if stuck:
        raise KeelError("\n".join(["git cannot merge these files:", *_pick_side(stuck)]))
    # Every file the merge changes, also notes the user staged with the markers still in.
    staged = git.paths(top, "diff", "--cached", "--name-only", "HEAD")
    changed = {*conflicts.notes, *staged} - {*conflicts.generated}
    marked = [
        f"{_relative(kb, top, path)} (line {line})"
        for path in sorted(changed)
        if (line := _first_marker(top / path)) is not None
    ]
    if marked:
        msg = "these files still have conflict markers: " + ", ".join(marked)
        raise KeelError(msg)


def _first_marker(file: Path) -> int | None:
    """Return the line of the first conflict marker in a text file, else None."""
    if not file.is_file() or _binary(file):
        return None
    lines = conflict_marker_lines(file.read_text(encoding="utf-8", errors="replace"))
    return lines[0] if lines else None


def _rebuild(kb: Kb) -> list[str]:
    """Rebuild the generated files and stage each one that changed; git may merge them wrongly."""
    build_index(kb)
    changed = git.paths(kb.root, "diff", "--name-only", "--relative")
    generated = [p for p in changed if _is_generated(p)]
    if generated:
        git.output(kb.root, "add", "--", *generated)
    return generated


def _finish_merge(kb: Kb, top: Path, generated: list[str], resolved: list[str]) -> None:
    if resolved:  # -A also stages a file the user deleted to resolve the conflict
        git.output(top, "add", "-A", "--", *resolved)
    _rebuild(kb)
    if generated:  # mark the conflicted ones resolved, now that keel index rewrote them
        git.output(top, "add", "-A", "--", *generated)
    git.output(kb.root, "commit", "-q", "--no-edit")


def _pick_side(paths: list[str]) -> list[str]:
    return [
        *(f"  {p}" for p in paths),
        "Keep one side: git checkout --ours -- <path> (yours) or --theirs (the team's),",
        "then git add <path>. If one side deleted the file: git add <path> keeps it,",
        "git rm <path> deletes it.",
    ]


def _conflict_report(kb: Kb, team: str, conflicts: Conflicts) -> list[str]:
    top, notes, others = conflicts.top, conflicts.notes, conflicts.others
    lines = [f"conflict with {team} in {len(notes) + len(others)} files:"]
    if notes:
        lines += [f"  {_relative(kb, top, p)}" for p in notes]
        lines += ["Each of these notes holds both versions, between <<<<<<< and >>>>>>>."]
        lines += ["Ask the owner which is right and keep one version."]
    if others:
        lines += ["git cannot merge these files line by line (binary, or deleted on one side):"]
        lines += _pick_side([_relative(kb, top, p) for p in others])
    return [*lines, "Then run: keel sync --continue", "To stop and go back: keel sync --abort"]
