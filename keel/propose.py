"""keel propose: commit KB paths on a new branch, for the team to review as a pull request."""

from keel import git
from keel.errors import KeelError
from keel.index import build_index
from keel.kb import Kb
from keel.lint import lint

KB_PATHS = ("kb", "raw", "evals", "registry.yaml")


def propose(kb: Kb, branch: str, message: str, summary: list[str] | None = None) -> str:
    """Index, lint, then commit KB paths on a new branch; return the commit summary."""
    git.require_git_mode(kb, "propose")
    build_index(kb)
    findings = lint(kb)
    if findings.errors:
        msg = f"lint has {len(findings.errors)} errors. Fix them first: keel lint"
        raise KeelError(msg)
    git.require_identity(kb)
    paths = [p for p in KB_PATHS if (kb.root / p).exists()]
    if not git.output(kb.root, "status", "--porcelain", "-z", "--", *paths):
        msg = f"nothing to propose under {', '.join(paths)}"
        raise KeelError(msg)
    _commit_on_branch(kb, branch, message, summary, paths)
    return git.output(kb.root, "show", "--stat", "--format=%h %B", "HEAD")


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
