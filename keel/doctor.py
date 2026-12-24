"""keel doctor: an offline health report that a user can paste to a maintainer, values redacted."""

import contextlib
import datetime as dt
import getpass
import json
import locale
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Literal

from keel import __version__, git, guard, project, workspace
from keel.agents import AGENTS, PROBE, REGISTRY, Agent, agents_named
from keel.db import has_duckdb
from keel.errors import KeelError
from keel.evals import run_eval
from keel.fts import FILE, SearchIndex
from keel.kb import API_VERSION, PACKAGE, Config, Kb, find_home
from keel.lint import lint, read_manifest
from keel.pii import load_pii
from keel.search import search
from keel.text import plural
from keel.wsplan.checks import findings

TIMEOUT = 5
KEEL_HOOK = "hook pre-tool"  # keel's hook command ends with this; a user hook may come first
Status = Literal["ok", "warn", "fail", "info"]
MARKS: dict[Status, str] = {"ok": "✓", "warn": "!", "fail": "✗", "info": "·"}
STALE_FETCH_DAYS = 7
MIN_RECALL = 0.8
EVAL_K = 5
MIN_NAME = 3  # a shorter name would replace parts of ordinary words
IGNORE_FILES = (".gitignore", ".gitattributes")
GIT_SETTINGS = ("core.autocrlf", "commit.gpgsign", "core.hooksPath", "pull.rebase")
BRANCHES = {"": "detached HEAD", "main": "main", "master": "master"}
SECONDS_PER_DAY = 86400


@dataclass
class Report:
    facts: list[tuple[str, str]] = field(default_factory=list)
    checks: list[tuple[Status, str, str, str]] = field(default_factory=list)  # area, text, fix

    def fact(self, name: str, value: object) -> None:
        self.facts.append((name, str(value)))

    def check(self, status: Status, area: str, text: str, fix: str = "") -> None:
        self.checks.append((status, area, text, fix))


def _run(*cmd: str, cwd: Path | None = None, stdin: str | None = None) -> tuple[int, str]:
    """Run a command offline with a timeout; never raises, so one broken tool is one finding."""
    try:
        out = subprocess.run(
            cmd,
            cwd=cwd,
            input=stdin,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
            env=os.environ | {"GIT_TERMINAL_PROMPT": "0"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, type(exc).__name__
    return out.returncode, (out.stdout or out.stderr).strip()


def _git_run(kb: Kb, *args: str) -> tuple[int, str]:
    return _run("git", *args, cwd=kb.home)


def _version(binary: str, *args: str) -> str:
    if not shutil.which(binary):
        return "not found"
    code, out = _run(binary, *(args or ("--version",)))
    return (
        out.splitlines()[0][:80] if code == 0 and out else f"found, version check failed ({code})"
    )


def _guarded(report: Report, area: str) -> Callable[[Callable[[], None]], None]:
    def run(step: Callable[[], None]) -> None:
        try:
            step()
        except Exception as exc:  # noqa: BLE001 - a doctor reports every failure and goes on
            report.check("fail", area, f"check crashed: {type(exc).__name__}: {exc}")

    return run


def _environment(report: Report) -> None:
    report.fact("keel", __version__)
    report.fact("python", f"{platform.python_version()} ({platform.python_implementation()})")
    report.fact("install", _install_kind())
    report.fact("os", f"{platform.system()} {platform.release()} {platform.machine()}")
    report.fact(
        "encoding",
        f"{sys.getfilesystemencoding()}, {locale.getpreferredencoding(do_setlocale=False)}",
    )
    report.fact("shell", Path(os.environ.get("SHELL", "unknown")).name)
    report.fact("terminal", "yes" if sys.stdout.isatty() else "no")
    report.fact("duckdb", _module_version("duckdb"))
    report.fact("docling (ingest extra)", _module_version("docling"))
    for binary in ("git", "uv", "gh"):
        report.fact(binary, _version(binary))
    for agent, binary in ((a.name, a.binary) for a in REGISTRY.values()):
        report.fact(f"agent {agent}", _version(binary))


def _module_version(name: str) -> str:
    try:
        from importlib.metadata import PackageNotFoundError, version  # noqa: PLC0415

        return version(name)
    except PackageNotFoundError:
        return "not installed"


def _install_kind() -> str:
    prefix = Path(sys.prefix).as_posix()
    if "/uv/tools/" in prefix:
        return "uv tool"
    if (PACKAGE.parent / "pyproject.toml").is_file():
        return "source checkout"
    return "virtualenv" if sys.prefix != sys.base_prefix else "system python"


def _install(report: Report) -> None:
    if platform.system() == "Windows":
        report.check("fail", "install", "Windows is not supported", "use macOS or Linux")
    on_path = shutil.which("keel")
    if not on_path:
        report.check(
            "fail",
            "install",
            "keel is not on PATH, so agent hooks cannot run and let every write through",
            "uv tool update-shell, then open a new terminal",
        )
        return
    code, out = _run(on_path, "--version")
    found = out.removeprefix("keel ").strip()
    if code != 0:
        report.check(
            "fail",
            "install",
            f"keel on PATH does not start ({code})",
            "uv tool install --force keel-kb",
        )
    elif found != __version__:
        report.check(
            "warn",
            "install",
            f"keel on PATH is {found}, this run is {__version__}: two installs",
            "uv tool upgrade keel-kb, and remove the other one",
        )
    else:
        report.check("ok", "install", f"keel on PATH is this keel ({found})")


def _kb_checks(report: Report, kb: Kb) -> None:
    _config_facts(report, kb.config)
    _content_facts(report, kb)
    _domains(report, kb)
    drafts = list(kb.inbox.glob("*.md")) if kb.inbox.is_dir() else []
    if drafts:
        report.check("info", "kb", f"{len(drafts)} inbox drafts not yet turned into notes")


def _config_facts(report: Report, config: Config) -> None:
    report.fact("kb mode", config.mode)
    report.fact(
        "kb apiVersion", f"keel/v{config.api_version} (keel reads up to keel/v{API_VERSION})"
    )
    report.fact("kb agents", ", ".join(config.agents) or "none")
    report.fact("kb domains", f"{len(config.domains)} listed")
    report.fact("kb repos", f"{len(config.repos)} listed")
    masking = config.masking
    packs = ", ".join(masking.packs)
    report.fact("kb masking", f"packs {packs}, {masking.errors}/{masking.warnings}")
    report.fact("kb review", f"{config.review_months} months, max {config.max_classification}")


def _content_facts(report: Report, kb: Kb) -> None:
    docs = kb.docs()
    kinds = Counter(d.type or "none" for d in docs)
    report.fact("kb docs", f"{len(docs)}: " + ", ".join(f"{k} {n}" for k, n in kinds.most_common()))
    raw = [
        p for p in kb.raw.rglob("*") if p.is_file() and p.name not in {"MANIFEST.csv", ".gitkeep"}
    ]
    rows = read_manifest(kb.manifest) if kb.manifest.exists() else []
    report.fact("kb raw files", f"{len(raw)} files, {len(rows)} manifest rows")


def _domains(report: Report, kb: Kb) -> None:
    """Compare domains in keel.yaml with the folders in kb/docs/, by count, never by name."""
    docs = kb.kb / "docs"
    folders = {p.name for p in docs.iterdir() if p.is_dir()} if docs.is_dir() else set()
    if not kb.config.domains and folders:
        report.check(
            "warn",
            "kb",
            f"domains: is empty but kb/docs/ has {plural(len(folders), 'folder')}, "
            "so lint and ingest do not check domain names",
            "list the folder names in domains: in keel.yaml",
        )
        return
    unlisted = folders - set(kb.config.domains)
    if unlisted:
        report.check(
            "warn",
            "kb",
            f"{plural(len(unlisted), 'folder')} in kb/docs/ not in domains:",
            "add them to domains: in keel.yaml, or move their notes",
        )


def _files(report: Report, kb: Kb) -> None:
    changes = project.pending_changes(kb.home, kb.config.mode, kb.config.agents)
    if changes:
        names = ", ".join(c.path for c in changes[:6])
        report.check(
            "warn",
            "files",
            f"{len(changes)} managed files differ from this keel: {names}",
            "keel upgrade",
        )
    else:
        report.check("ok", "files", "managed files match this keel")
    for name in IGNORE_FILES:
        missing = _missing_lines(kb.home / name, project.ASSETS / name.removeprefix("."))
        if missing:
            report.check(
                "warn", "files", f"{name} misses {len(missing)} keel lines", "keel upgrade"
            )
    unknown = [a for a in kb.config.agents if a not in AGENTS]
    if unknown:
        report.check("fail", "files", f"unknown agents in keel.yaml: {', '.join(unknown)}")


def _missing_lines(have: Path, want: Path) -> list[str]:
    """Return the lines of a keel asset, blanks and comments aside, that the KB's copy lacks."""
    present = set(have.read_text(encoding="utf-8").splitlines()) if have.is_file() else set()
    wanted = want.read_text(encoding="utf-8").splitlines()
    return [x for x in wanted if x.strip() and not x.startswith("#") and x not in present]


def _hooks(report: Report, kb: Kb) -> None:
    """Run each agent's configured hook command on a fake raw/ write: it must block."""
    for agent in agents_named(kb.config.agents):
        _hook_blocks(report, kb, agent)
        if workspace.is_set_up(kb):
            _workspace_hook_blocks(report, kb, agent)
        if agent.note:
            report.check("info", "hooks", f"{agent.name}: {agent.note}")


def _keel_commands(node: object) -> list[str]:
    """Return the hook commands in a settings tree that are keel's, in file order."""
    if isinstance(node, dict):
        found = [node["command"]] if isinstance(node.get("command"), str) else []
        return found + [c for v in node.values() for c in _keel_commands(v)]
    if isinstance(node, list):
        return [c for v in node for c in _keel_commands(v)]
    return []


def _own_commands(tree: object, kb: Kb, *, workspace: bool) -> list[str]:
    """Return keel's hook commands that name this KB: a workspace file can hold several KBs."""
    own = f" -C {kb.home.name} {KEEL_HOOK}" if workspace else KEEL_HOOK  # the space ends a name
    return [c for c in _keel_commands(tree) if c.endswith(own)]


def _hook_blocks(report: Report, kb: Kb, agent: Agent) -> None:
    _probe(report, kb, agent, kb.home)


def _workspace_hook_blocks(report: Report, kb: Kb, agent: Agent) -> None:
    _probe(report, kb, agent, kb.home.parent, workspace=True)


def _probe(report: Report, kb: Kb, agent: Agent, base: Path, *, workspace: bool = False) -> None:
    """Run keel's hook command from the hook file at `base` on a fake write to the KB's raw/."""
    path = base / agent.hook_file
    name = agent.name
    where = "workspace " if workspace else ""
    fix = "keel workspace" if workspace else "keel upgrade"
    if not path.is_file():
        report.check("fail", "hooks", f"{name}: {where}{agent.hook_file} is missing", fix)
        return
    try:
        tree = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        tree = None
    commands = _own_commands(tree, kb, workspace=workspace)
    if not commands:
        report.check("fail", "hooks", f"{name}: no keel hook in {where}{agent.hook_file}", fix)
        return
    # The event names the KB from where the agent runs: a bare raw/ is outside it in a workspace.
    probe = PROBE if not workspace else f"{kb.home.name}/{PROBE}"
    event = json.dumps(
        {**json.loads(json.dumps(agent.probe).replace(PROBE, probe)), "cwd": str(base)}
    )
    cwd = path.parent if agent.hook_in_hook_folder else base
    code, out = _run("sh", "-c", commands[0], cwd=cwd, stdin=event)
    blocked = code == guard.BLOCKED or '"deny"' in out
    if blocked and not (kb.raw / Path(PROBE).name).exists():
        text = (
            "the workspace hook blocks a write to the KB's raw/"
            if workspace
            else "the hook blocks a write to raw/"
        )
        report.check("ok", "hooks", f"{name}: {text}")
        return
    report.check(
        "fail",
        "hooks",
        f"{name}: the {where}hook did not block a write to raw/ (exit {code})",
        "make sure that keel is on PATH, then " + fix,
    )


def _workspace(report: Report, kb: Kb) -> None:
    if not workspace.is_set_up(kb):
        report.fact("workspace", "not set up (fine for a personal KB)")
        return
    report.fact("workspace", "set up")
    failed = False
    try:
        pending = workspace.pending(kb)
    except KeelError as exc:
        pending, failed = [], True
        report.check("fail", "workspace", str(exc), "fix the file, then run keel workspace")
    if pending:
        report.check(
            "warn", "workspace", f"{len(pending)} team folder files differ", "keel workspace"
        )
    problems = findings(kb)
    for text, fix in problems:
        report.check("warn", "workspace", text, fix)
    root = kb.home.parent
    missing = [
        u for u in kb.config.repos if not (root / workspace.repo_folder(u) / ".git").exists()
    ]
    if missing:
        report.check(
            "warn", "workspace", f"{len(missing)} repos in repos: are not cloned", "keel workspace"
        )
    if not pending and not missing and not problems and not failed:
        report.check("ok", "workspace", "team folder matches keel.yaml")


def _index(report: Report, kb: Kb) -> None:
    _search_index(report, kb)
    _data_tables(report, kb)
    started = time.perf_counter()
    search(kb, "doctor probe", 5, None)
    report.fact("search time", f"{(time.perf_counter() - started) * 1000:.0f} ms for one query")


def _search_index(report: Report, kb: Kb) -> None:
    if not (kb.index_dir / FILE).is_file():
        report.check("warn", "index", "no search index, so search scans every file", "keel index")
    elif (index := SearchIndex.open(kb)) is None:
        report.check("warn", "index", "search index is older than the notes", "keel index")
    else:
        index.close()
        report.check("ok", "index", "search index is current")


def _data_tables(report: Report, kb: Kb) -> None:
    cards = [d for d in kb.docs() if d.type == "data-dictionary"]
    if cards and not has_duckdb():
        report.check(
            "fail",
            "index",
            f"{len(cards)} data tables but DuckDB is missing",
            "uv tool install --force keel-kb",
        )
    elif cards and not kb.db_path.is_file():
        report.check("warn", "index", f"{len(cards)} data tables are not loaded", "keel index")


def _quality(report: Report, kb: Kb) -> None:
    _lint_quality(report, kb)
    _eval_quality(report, kb)


def _lint_quality(report: Report, kb: Kb) -> None:
    findings = lint(kb)
    shapes = Counter(_shape(m) for m in findings.errors + findings.warnings)
    top = "; ".join(f"{n}x {s}" for s, n in shapes.most_common(5))
    if findings.errors:
        report.check(
            "fail",
            "lint",
            f"{len(findings.errors)} errors, {len(findings.warnings)} warnings",
            "keel lint",
        )
    elif findings.warnings:
        report.check("warn", "lint", f"0 errors, {len(findings.warnings)} warnings", "keel lint")
    else:
        report.check("ok", "lint", "0 errors, 0 warnings")
    if top:
        report.fact("lint top", top)


def _eval_quality(report: Report, kb: Kb) -> None:
    evals = run_eval(kb, EVAL_K)
    if evals is None or not evals.cases:  # a developer check: no golden file, no line
        return
    recall = f"recall@{EVAL_K} {evals.recall:.0%} on {evals.cases} questions"
    if evals.recall < MIN_RECALL:
        report.check("warn", "eval", recall, "keel eval")
    else:
        report.check("ok", "eval", recall)


def _shape(message: str) -> str:
    """Keep what a lint message says, drop which note or value it is about."""
    text = message.split(": ", 1)[-1]
    text = re.sub(r"'[^']*'|`[^`]*`|\[[^\]]*\]", "<x>", text)
    text = re.sub(r"\S*[/\\]\S*|\S+\.md\b", "<path>", text)
    return re.sub(r"\d+", "N", text)[:90]


def _git(report: Report, kb: Kb) -> None:
    code, top = _git_run(kb, "rev-parse", "--show-toplevel") if shutil.which("git") else (1, "")
    if code == 0:
        _git_facts(report, kb, Path(top))
        _git_state(report, kb)
    elif kb.config.mode == "git":
        report.check(
            "warn", "git", "mode is git, but the KB is not in a git repository", "git init -b main"
        )


def _git_facts(report: Report, kb: Kb, top: Path) -> None:
    """Where the repository starts, its origin host, and the kind of branch, never names."""
    root = "the KB folder" if top.resolve() == kb.home.resolve() else "a folder above the KB"
    report.fact("git root", root)
    code, url = _git_run(kb, "remote", "get-url", "origin")
    report.fact("git origin", _host(url) if code == 0 else "none")
    _, branch = _git_run(kb, "branch", "--show-current")
    report.fact("git branch", BRANCHES.get(branch, "a proposal or other branch"))


def _git_state(report: Report, kb: Kb) -> None:
    """Fail when git has no author or an operation stopped half way."""
    if _git_run(kb, "var", "GIT_AUTHOR_IDENT")[0] != 0:
        report.check(
            "fail",
            "git",
            "git does not know who you are",
            'git config --global user.name "Your Name"',
        )
    if _git_run(kb, "rev-parse", "-q", "--verify", "MERGE_HEAD")[0] == 0:
        report.check(
            "fail",
            "git",
            "a sync (merge) is in progress",
            "keel sync --continue, or keel sync --abort",
        )
    if operation := git.open_operation(kb.home):
        report.check(
            "fail",
            "git",
            f"a {operation} is in progress",
            f"finish or abort the git {operation}",
        )


def _git_sync(report: Report, kb: Kb) -> None:
    """Local state against the team: changes, ahead and behind, last fetch, merge settings."""
    if not shutil.which("git") or _git_run(kb, "rev-parse", "--git-dir")[0] != 0:
        return
    _git_changes(report, kb)
    _git_upstream(report, kb)
    _git_last_fetch(report, kb)
    _git_settings(report, kb)


def _git_changes(report: Report, kb: Kb) -> None:
    _, status = _git_run(kb, "status", "--porcelain", "--", ".")
    lines = status.splitlines()
    new = sum(x.startswith("??") for x in lines)
    report.fact("git changes", f"{len(lines) - new} changed, {new} new")
    if kb.config.mode == "local":
        report.check(
            "info", "git", "mode is local: keel does not run git, so changes stay uncommitted"
        )
    elif lines:
        report.check(
            "warn",
            "git",
            f"{plural(len(lines), 'file')} changed in the KB, not committed or proposed",
            'keel propose --branch kb/<topic> --summary "..."',
        )


def _git_upstream(report: Report, kb: Kb) -> None:
    code, counts = _git_run(kb, "rev-list", "--left-right", "--count", "HEAD...@{upstream}")
    if code == 0 and counts:
        ahead, behind = counts.split()
        report.fact("git upstream", f"{ahead} ahead, {behind} behind (as of the last fetch)")


def _git_last_fetch(report: Report, kb: Kb) -> None:
    code, gitdir = _git_run(kb, "rev-parse", "--absolute-git-dir")
    fetched = Path(gitdir) / "FETCH_HEAD"
    if code != 0 or not fetched.is_file():
        return
    days = (time.time() - fetched.stat().st_mtime) / SECONDS_PER_DAY
    report.fact("git last fetch", f"{days:.0f} days ago")
    if days > STALE_FETCH_DAYS and kb.config.mode == "git":
        report.check("warn", "git", f"last sync with the team was {days:.0f} days ago", "keel sync")


def _git_settings(report: Report, kb: Kb) -> None:
    _, attr = _git_run(kb, "check-attr", "merge", "--", "raw/MANIFEST.csv")
    if not attr.endswith("union"):
        report.check("warn", "git", "raw/MANIFEST.csv is not merge=union", "keel upgrade")
    for key in GIT_SETTINGS:
        code, value = _git_run(kb, "config", key)
        if code == 0:
            report.fact(f"git {key}", value)


def _host(url: str) -> str:
    """Return only the host of a remote URL, never the organization or repository."""
    match = re.match(r"^(?:[a-z+]+://)?(?:[^@/]+@)?([^/:]+)", url)
    return match.group(1) if match else "set"


def _redact(text: str, kb: Kb | None) -> str:
    """Replace values that identify the user, the machine, or the KB; then mask any PII."""
    names: list[tuple[str, str]] = []
    if kb is not None:
        # The full path, not the bare folder name: a folder called kb would replace every "kb".
        names += [(str(kb.home), "<kb>"), (kb.config.name, "<name>")]
    names += [(str(Path.home()), "~"), (socket.gethostname(), "<host>")]
    with contextlib.suppress(KeyError, OSError):
        names.append((getpass.getuser(), "<user>"))
    for value, label in sorted(names, key=lambda pair: -len(pair[0])):
        if len(value) >= MIN_NAME:
            text = re.sub(rf"(?<![\w.-]){re.escape(value)}(?![\w-])", label, text)
    scanner = load_pii((PACKAGE / "pii",), ("secrets", "payment", "contact", "infra", "indonesia"))
    return scanner.mask(text, {r.label for r in scanner.rules})


def _render(report: Report) -> str:
    width = max((len(n) for n, _ in report.facts), default=10)
    lines = [
        f"keel doctor  {dt.datetime.now(dt.UTC):%Y-%m-%d %H:%M} UTC",
        "Values that identify you or your KB are replaced.",
        "",
        "Environment",
    ]
    lines += [f"  {n:<{width}}  {v}" for n, v in report.facts]
    lines += ["", "Checks"]
    for status, area, text, fix in report.checks:
        lines.append(f"  [{MARKS[status]}] {area:<9} {text}" + (f"   fix: {fix}" if fix else ""))
    tally = Counter(status for status, *_ in report.checks)
    lines += ["", f"Summary: {tally['fail']} problems, {tally['warn']} warnings, {tally['ok']} ok"]
    return "\n".join(lines) + "\n"


def doctor(start: Path, folder: Path | None) -> tuple[str, bool]:
    """Run every check offline; return the redacted report and whether a problem was found."""
    report = Report()
    guard = _guarded(report, "doctor")
    guard(lambda: _environment(report))
    guard(lambda: _install(report))
    kb = None
    try:
        kb = Kb.load(find_home(folder or start))
    except KeelError as exc:
        report.check("info" if "no keel.yaml" in str(exc) else "fail", "kb", str(exc))
    if kb is not None:
        steps = (_kb_checks, _files, _hooks, _workspace, _index, _quality, _git, _git_sync)
        for step in steps:
            _guarded(report, step.__name__.strip("_"))(partial(step, report, kb))
    text = _redact(_render(report), kb)
    return text, any(status == "fail" for status, *_ in report.checks)


def copy_to_clipboard(text: str) -> str | None:
    """Copy with the first clipboard tool found; return its name, or None."""
    for cmd in (
        ["pbcopy"],
        ["wl-copy"],
        ["xclip", "-selection", "clipboard"],
        ["xsel", "--clipboard", "--input"],
    ):
        if shutil.which(cmd[0]) and _run(*cmd, stdin=text)[0] == 0:
            return cmd[0]
    return None
