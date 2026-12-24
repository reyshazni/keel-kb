"""keel mode: switch a KB between local and git mode, and set up or leave git safely."""

import contextlib
import re
import shutil

from keel import git
from keel.errors import KeelError
from keel.kb import CONFIG, MODES, Kb
from keel.lint import lint
from keel.project import upgrade
from keel.text import plural

_MODE_LINE = re.compile(r"^mode:[^\n]*$", re.MULTILINE)


def switch_mode(kb: Kb, mode: str, *, force: bool = False) -> list[str]:
    """Change mode in keel.yaml, refresh the files keel manages, and set up or leave git safely."""
    if mode not in MODES:
        msg = f"mode must be one of {', '.join(MODES)}"
        raise KeelError(msg)
    if kb.config.mode == mode:
        return [f"already in mode {mode}"]
    repo = shutil.which("git") is not None and git.succeeds(kb.home, "rev-parse", "--show-toplevel")
    notes = _before_switch(kb, mode, repo=repo, force=force)
    _set_mode_line(kb, mode)
    changed = upgrade(Kb.load(kb.home), check=False)
    notes.append(f"mode: {mode}. Updated {plural(len(changed), 'file')} keel manages")
    if mode == "git":
        return [*notes, *_into_git(kb, repo=repo), *_lint_warning(kb)]
    if repo:
        notes.append("keel no longer runs git here. Your changes stay in the folder, not committed")
        notes.append("mode is in keel.yaml: if you commit it, it changes for your teammates too")
    return notes


def _before_switch(kb: Kb, mode: str, *, repo: bool, force: bool) -> list[str]:
    """Run every check before keel.yaml changes, so a refusal leaves the KB as it was."""
    if mode == "git":
        _require_git(kb, repo=repo)
        return []
    return _leave_git(kb, force=force) if repo else []


def _require_git(kb: Kb, *, repo: bool) -> None:
    if shutil.which("git") is None:
        msg = "git not found. Install git first: see the Installation page"
        raise KeelError(msg)
    if not repo:
        git.require_identity(kb)


def _leave_git(kb: Kb, *, force: bool) -> list[str]:
    """Refuse to strand work that exists only here, then go back to the team branch."""
    work = _unshared_work(kb)
    if work and not force:
        msg = (
            "this KB has work that only exists on this computer: "
            + ", ".join(work)
            + ". Push it or run keel propose first, or run keel mode local --force"
        )
        raise KeelError(msg)
    moved = _back_to_team_branch(kb)
    return [moved] if moved else []


def _set_mode_line(kb: Kb, mode: str) -> None:
    """Rewrite only the mode line of keel.yaml, so comments and every other key stay."""
    path = kb.home / CONFIG
    text = path.read_text(encoding="utf-8")
    if _MODE_LINE.search(text):
        text = _MODE_LINE.sub(f"mode: {mode}", text, count=1)
    else:
        text = "\n".join([*text.splitlines(), f"mode: {mode}\n"])
    path.write_text(text, encoding="utf-8")


def _unshared_work(kb: Kb) -> list[str]:
    """List commits that exist only on this computer: not pushed, or on a branch never pushed."""
    work = []
    if git.succeeds(kb.home, "rev-parse", "--verify", "-q", "@{upstream}"):
        ahead = git.output(kb.home, "rev-list", "--count", "@{upstream}..HEAD").strip()
        if ahead != "0":
            work.append(f"{plural(int(ahead), 'commit')} not pushed")
    elif "origin" in git.remotes(kb.home):
        with contextlib.suppress(KeelError):
            team = git.team_branch(kb)
            only_here = git.output(kb.home, "rev-list", "--count", f"{team}..HEAD").strip()
            if only_here != "0":
                work.append(f"{plural(int(only_here), 'commit')} on a branch that is not pushed")
    return work


def _back_to_team_branch(kb: Kb) -> str | None:
    """After a proposal, go back to main, but only when nothing would be left behind."""
    branch = git.current_branch(kb.home)
    main = next(
        (b for b in ("main", "master") if git.succeeds(kb.home, "rev-parse", "--verify", "-q", b)),
        None,
    )
    if main is None or branch in {"", main}:
        return None
    if git.has_uncommitted(kb.home):
        return f"stayed on {branch}: it has changes that are not committed"
    git.output(kb.home, "switch", "-q", main)
    return f"switched from {branch} to {main}"


def _into_git(kb: Kb, *, repo: bool) -> list[str]:
    """Start the repository, or list what local mode left uncommitted; then say how to share."""
    notes = [] if repo else [_start_repository(kb)]
    if repo and (pending := git.paths(kb.home, "status", "--porcelain", "--", ".")):
        notes.append(
            f"{plural(len(pending), 'file')} changed in local mode or by this switch: "
            "not committed yet. Send them for review: "
            'keel propose --branch kb/<topic> --summary "..."'
        )
    if "origin" not in git.remotes(kb.home):
        notes.append(
            "To share it: create an empty private repository, then run "
            "git remote add origin <url> and git push -u origin main"
        )
    return notes


def _start_repository(kb: Kb) -> str:
    git.output(kb.home, "init", "-q", "-b", "main")
    git.output(kb.home, "add", "-A")
    git.output(kb.home, "commit", "-q", "-m", "docs: start the knowledge base in git mode")
    return "made a git repository with a first commit on main"


def _lint_warning(kb: Kb) -> list[str]:
    """Warn when the KB fails lint under git mode's stricter rules."""
    errors = len(lint(Kb.load(kb.home)).errors)
    if not errors:
        return []
    warning = (
        f"keel lint finds {plural(errors, 'error')}: git mode needs more fields per note "
        "(owner, sources, review dates). Run keel lint, and ask your agent to fill them"
    )
    return [warning]
