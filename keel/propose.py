"""keel propose: send approved KB changes to the team, as a branch for review or a direct push."""

from typing import NamedTuple

from keel import git
from keel.errors import KeelError
from keel.index import build_index
from keel.kb import Kb
from keel.lint import lint
from keel.sync import sync

KB_PATHS = ("kb", "raw", "evals", "registry.yaml")


def propose(kb: Kb, branch: str | None, message: str, summary: list[str] | None = None) -> str:
    """Index and lint, then commit KB paths and send them the way publish in keel.yaml says."""
    git.require_git_mode(kb, "propose")
    build_index(kb)
    findings = lint(kb)
    if findings.errors:
        msg = f"lint has {len(findings.errors)} errors. Fix them first: keel lint"
        raise KeelError(msg)
    git.require_identity(kb)
    paths = [p for p in KB_PATHS if (kb.root / p).exists()]
    changed = bool(git.output(kb.root, "status", "--porcelain", "-z", "--", *paths))
    if kb.config.publish == "push":
        return _push(kb, Commit(message, summary, paths), changed=changed)
    if not changed:
        msg = f"nothing to propose under {', '.join(paths)}"
        raise KeelError(msg)
    if not branch:
        msg = "--branch is required when publish is pr, for example --branch kb/refund-limit"
        raise KeelError(msg)
    _commit_on_branch(kb, branch, message, summary, paths)
    return git.output(kb.root, "show", "--stat", "--format=%h %B", "HEAD")


class Commit(NamedTuple):
    message: str
    summary: list[str] | None
    paths: list[str]


def _push(kb: Kb, commit: Commit, *, changed: bool) -> str:
    """Commit on the default branch, merge the team's changes, then push it."""
    main = git.team_branch(kb).split("/", 1)[1]
    if git.current_branch(kb.root) != main:
        git.output(kb.root, "switch", "-q", main)  # uncommitted changes come along
    if changed:
        body = ["-m", "\n".join(f"- {line}" for line in commit.summary)] if commit.summary else []
        git.output(kb.root, "add", "--", *commit.paths)
        git.output(kb.root, "commit", "-q", "-m", commit.message, *body, "--", *commit.paths)
    result = sync(kb)
    if result.stopped:
        steps = "Resolve it, run keel sync --continue, then keel propose again to push."
        raise KeelError("\n".join([*result.lines, steps]))
    if not git.output(kb.root, "rev-list", f"origin/{main}..HEAD").strip():
        msg = f"nothing to propose: {main} has no changes that origin lacks"
        raise KeelError(msg)
    pushed = git.run(kb.root, "push", "-q", "origin", f"HEAD:{main}")
    if pushed.returncode != 0:
        why = pushed.stderr.strip() or pushed.stdout.strip()
        hint = f"If {main} is protected, set publish: pr in keel.yaml"
        msg = f"git push to {main} failed: {why}\n{hint}"
        raise KeelError(msg)
    return f"pushed to {main}\n" + git.output(kb.root, "show", "--stat", "--format=%h %B", "HEAD")


def _commit_on_branch(
    kb: Kb, branch: str, message: str, summary: list[str] | None, paths: list[str]
) -> None:
    """Commit paths on a new branch; on failure go back and delete the branch."""
    start = git.current_branch(kb.root) or git.head(kb.root)
    git.output(kb.root, "switch", "-c", branch)
    try:
        git.output(kb.root, "add", "--", *paths)
        # Only KB paths: other files the user staged stay staged and out of this commit.
        body = ["-m", "\n".join(f"- {line}" for line in summary)] if summary else []
        git.output(kb.root, "commit", "-q", "-m", message, *body, "--", *paths)
    except KeelError:
        # Both branches point at the same commit, so the changes come back along.
        git.output(kb.root, "checkout", "-q", start)
        git.output(kb.root, "branch", "-q", "-D", branch)
        raise
