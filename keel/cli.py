"""The `keel` command line: parse arguments, call the library, print for humans and agents."""

import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from keel import __version__, db, graph, guard, project, ui, workspace
from keel.connectors import is_connector
from keel.doctor import copy_to_clipboard, doctor
from keel.errors import KeelError
from keel.evals import run_eval
from keel.importer import Importer
from keel.index import build_index
from keel.ingest import IMAGE_MODES, Original, capture, ingest
from keel.kb import AGENTS, CONFIG, EXTERNAL_SOURCE, MODES, Config, Doc, Kb, find_home, user_name
from keel.lint import CLASSES, fix_pii, lint, stale
from keel.metrics import bind_period, check_period, find_metrics, metric_query
from keel.propose import propose, switch_mode, sync, sync_abort, sync_continue
from keel.scaffold import new_doc
from keel.search import search

Command = Callable[[Kb, argparse.Namespace], int]
Standalone = Callable[[argparse.Namespace], int]
SQL_LIMIT = 200
CHARS_PER_TOKEN = 4
AMBIGUOUS = 2
MAX_HEADING_LEVEL = 6
BINARY_PROBE_BYTES = 8192
DOC_TYPES = "note | metric | sop | policy | guide | faq | reference | decision | source | connector"


def _search(kb: Kb, args: argparse.Namespace) -> int:
    hits = search(kb, " ".join(args.query), n=args.n, domain=args.domain, include_inactive=args.all)
    if args.json:
        print(json.dumps([asdict(h) for h in hits], ensure_ascii=False, indent=1))
        return 0
    if not hits:
        print(
            "No match in the KB. Try other terms or `keel glossary <term>`. "
            "If still nothing: answer 'Not in the KB'."
        )
        return 0
    for hit in hits:
        flag = "" if hit.status in {"active", ""} else f"  [{hit.status.upper()}]"
        flag += "  [weak]" if hit.weak else ""
        print(f"[{hit.score}] {hit.id}  {hit.path}{flag}")
        print(f"    {hit.title} : {hit.summary}")
        for snippet in hit.snippets:
            under = f" [{snippet.heading}]" if snippet.heading else ""
            print(f"    L{snippet.line}{under}: {snippet.text}")
    if all(hit.weak for hit in hits):
        print("All matches are weak. If no snippet answers the question, answer 'Not in the KB'.")
    return 0


def _line_range(lines: list[str], span: str | None) -> tuple[int, int]:
    """1-based inclusive (start, end) for a START:END span, or the whole file."""
    if not span:
        return 1, len(lines)
    start, _, end = span.partition(":")
    if not all(part.isdecimal() or not part for part in (start, end)):
        msg = "--lines takes START:END, for example 20:60"
        raise KeelError(msg)
    first, last = int(start or 1), min(len(lines), int(end or len(lines)))
    if not 1 <= first <= last:
        msg = f"--lines {span} holds no lines. This doc has lines 1 to {len(lines)}"
        raise KeelError(msg)
    return first, last


def _sections(lines: list[str], section: str) -> list[tuple[int, int]]:
    """1-based inclusive (start, end) of each section whose heading holds the text."""
    target = section.lower().lstrip("# ").strip()
    headings = _headings(lines)
    found = [(i, level) for i, level, h in headings if target in h.lstrip("#").lower()]
    if not found:
        msg = "section not found. Headings: " + " | ".join(h.strip() for _, _, h in headings)
        raise KeelError(msg)
    return [
        (start, next((i - 1 for i, lv, _ in headings if i > start and lv <= level), len(lines)))
        for start, level in found
    ]


def _headings(lines: list[str]) -> list[tuple[int, int, str]]:
    """(line number, level, line) for each heading outside fenced code blocks."""
    found, fenced = [], False
    for number, line in enumerate(lines, 1):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced and _is_heading(line):
            found.append((number, len(line) - len(line.lstrip("#")), line))
    return found


def _is_heading(line: str) -> bool:
    hashes = len(line) - len(line.lstrip("#"))
    return 1 <= hashes <= MAX_HEADING_LEVEL and line[hashes : hashes + 1] in {" ", "\t"}


def _tokens(text: str) -> int:
    """Estimate tokens as characters / 4, the usual rule of thumb for English text."""
    return max(1, len(text) // CHARS_PER_TOKEN)


def _toc(lines: list[str]) -> list[str]:
    """Return one line per heading: line number, words until the next heading, the heading."""
    heads = [(i, line) for i, _, line in _headings(lines)]
    if not heads:
        return ["(no headings)"]
    bounds = [i for i, _ in heads[1:]] + [len(lines) + 1]
    rows = []
    for (start, head), stop in zip(heads, bounds, strict=True):
        words = sum(len(line.split()) for line in lines[start : stop - 1])
        rows.append(f"L{start:<5} {words:>5} words  {head}")
    return rows


def _load(kb: Kb, ref: str) -> Doc:
    """Return the doc for an id or path, refusing binary files such as the DuckDB cache."""
    path = kb.resolve(ref)
    if path is None:
        msg = f"no doc with id or path '{ref}'. Use `keel search` first."
        raise KeelError(msg)
    with path.open("rb") as f:
        if b"\0" in f.read(BINARY_PROBE_BYTES):
            msg = f"{kb.show(path)} is not a text file"
            raise KeelError(msg)
    return Doc.load(path)


def _get(kb: Kb, args: argparse.Namespace) -> int:
    doc = _load(kb, args.ref)
    path, lines = doc.path, doc.text.splitlines()
    if args.toc:
        words = len(doc.body.split())
        print(
            f"# {kb.show(path)}  ({len(lines)} lines, {words} words, ~{_tokens(doc.text)} tokens)"
        )
        print("\n".join(_toc(lines)))
        return 0
    sections = _sections(lines, args.section) if args.section else []
    start, end = sections[0] if sections else _line_range(lines, args.lines)
    shown = "\n".join(lines[start - 1 : end])
    print(f"# {kb.show(path)}  (lines {start}-{end} of {len(lines)}, ~{_tokens(shown)} tokens)")
    if len(sections) > 1:
        others = ", ".join(f"--lines {s}:{e}" for s, e in sections[1:])
        print(f"# note: {len(sections)} headings match, this is the first. Others: {others}")
    sources = doc.items("sources")
    if sources:
        cited = (s if EXTERNAL_SOURCE.match(s) else kb.show(kb.root / s) for s in sources)
        print("# sources: " + ", ".join(cited))
    for line in lines[start - 1 : end]:
        print(line)
    return 0


def _glossary(kb: Kb, args: argparse.Namespace) -> int:
    rows = kb.glossary()
    if args.term:
        term = " ".join(args.term).lower()
        rows = [r for r in rows if any(term in n.lower() for n in r.names)]
    if not rows:
        print("No glossary entry.")
    for row in rows:
        print(f"{row.term}  [{', '.join(row.aliases)}]  {row.meaning}")
    return 0


def _source(kb: Kb, args: argparse.Namespace) -> int:
    cards = [d for d in kb.docs() if d.type == "source"]
    if args.tool:
        wanted = args.tool.lower()
        hits = [d for d in cards if is_connector(d.meta) and wanted in d.field("tool").lower()]
        if not hits:
            print(
                f"No connector card for '{args.tool}'. Before you use this connector, run the "
                "kb-connect skill (.agents/skills/kb-connect/SKILL.md) to probe it and write "
                "its card."
            )
            return 1
        for doc in hits:
            print(f"# {kb.show(doc.path)}")
            print(doc.text)
        return 0
    if args.ref:
        path = kb.resolve(args.ref)
        if path is None:
            msg = f"no source card '{args.ref}'"
            raise KeelError(msg)
        print(path.read_text(encoding="utf-8"))
        return 0
    if not cards:
        print("No source cards yet (kb/sources/).")
    for doc in cards:
        tool = f" | tool: {doc.field('tool')}" if is_connector(doc.meta) else ""
        print(
            f"{doc.id}  [{doc.field('classification')}] "
            f"{doc.field('title')} : {doc.field('summary')}"
            f" | system: {doc.field('system', '?')} | where: {doc.field('location', '?')}{tool}"
        )
    return 0


def _schema(kb: Kb, args: argparse.Namespace) -> int:
    for doc in kb.docs():
        if doc.type == "data-dictionary" and args.table in {None, doc.field("table")}:
            print(f"{doc.id}  table={doc.field('table')}  [{doc.status}] {doc.field('summary')}")
    for table, columns in db.tables(kb):
        if args.table in {None, table}:
            print(f"\n{table}: " + ", ".join(f"{name} {kind}" for name, kind in columns))
    return 0


def _print_select(kb: Kb, query: str, limit: int) -> None:
    columns, rows = db.run_select(kb, query, limit)
    print("\t".join(columns))
    for row in rows:
        print("\t".join("" if v is None else str(v) for v in row))
    print(f"({len(rows)} rows, limit {limit})", file=sys.stderr)


def _sql(kb: Kb, args: argparse.Namespace) -> int:
    _print_select(kb, " ".join(args.query), args.limit)
    return 0


def _metric(kb: Kb, args: argparse.Namespace) -> int:
    check_period(args.start, args.end)
    ref = " ".join(args.ref)
    found = find_metrics(kb, ref)
    if not found:
        msg = f"no metric matches '{ref}'. List them with: keel search metric"
        raise KeelError(msg)
    if len(found) > 1:
        print("More than one metric matches. Ask the user which one they mean:")
        for doc in found:
            print(f"  {doc.id}  : {doc.field('summary')}")
        return AMBIGUOUS
    doc = found[0]
    engine, query = doc.field("engine"), metric_query(doc.body)
    print(f"# metric {doc.id} ({doc.field('title')}), unit: {doc.field('unit')}, engine: {engine}")
    print(f"# {doc.field('summary')}")
    print(f"# doc: {kb.show(doc.path)}")
    if engine != "keel-sql":
        print("# This metric is answered outside the KB. Run the query below there:")
        for card in doc.items("uses"):
            print(f"#   see pointer card: keel source {card}")
        print(bind_period(query, args.start, args.end) if args.start else query)
        return 0
    if not (args.start and args.end):
        print(query)
        print(
            "# Add --from YYYY-MM-DD --to YYYY-MM-DD to run it. --to is exclusive.", file=sys.stderr
        )
        return 0
    print(f"# period: {args.start} to {args.end} (end exclusive)")
    _print_select(kb, bind_period(query, args.start, args.end), SQL_LIMIT)
    return 0


def _graph(kb: Kb, args: argparse.Namespace) -> int:
    if args.action == "build":
        built = graph.build_graph(kb, kb.docs())
        graph.save_graph(kb, built)
        print(f"graph: {len(built['nodes'])} nodes, {len(built['edges'])} edges")
        return 0
    loaded = graph.load_graph(kb)
    if args.action in {"neighbors", "path"} and not args.ref:
        msg = "usage: keel graph neighbors <id|term> [--depth 2] [--rel depends_on]"
        raise KeelError(msg)
    if args.action == "neighbors":
        start = graph.find_node(kb, loaded, args.ref)
        print("\n".join(graph.neighbors(loaded, start, args.depth, args.rel, args.limit)))
    elif args.action == "path":
        if not args.to:
            msg = "usage: keel graph path <from> --to <to>"
            raise KeelError(msg)
        start, goal = graph.find_node(kb, loaded, args.ref), graph.find_node(kb, loaded, args.to)
        steps = graph.shortest_path(loaded, start, goal)
        print("\n".join(steps) if steps else f"No path between {start} and {goal}.")
    elif args.action == "orphans":
        print("\n".join(graph.orphans(loaded)) or "No orphan docs.")
    elif args.format == "json":
        print(json.dumps(loaded, ensure_ascii=False, indent=1))
    else:
        export = graph.to_mermaid if args.format == "mermaid" else graph.to_dot
        print("\n".join(export(loaded)))
    return 0


def _index(kb: Kb, _: argparse.Namespace) -> int:
    report = build_index(kb)
    print(
        f"indexed {report.docs} docs across {report.domains} domains; "
        f"graph {report.nodes} nodes, {report.edges} edges; mode: {kb.config.mode}"
    )
    print(report.tables)
    return 0


def _lint(kb: Kb, args: argparse.Namespace) -> int:
    if args.fix_pii:
        for path in fix_pii(kb):
            print(f"masked: {kb.rel(path)}")
    findings = lint(kb)
    for warning in findings.warnings:
        print(f"WARN  {warning}")
    for error in findings.errors:
        print(f"ERROR {error}")
    print(
        f"lint: {findings.docs} docs, {len(findings.errors)} errors, "
        f"{len(findings.warnings)} warnings"
    )
    return 1 if findings.errors else 0


def _stale(kb: Kb, args: argparse.Namespace) -> int:
    rows = stale(kb, args.within)
    for days, owner, doc_id, path in rows:
        print(f"{days:>5}d  {owner:<18} {doc_id}  {path}")
    if not rows:
        print(f"Nothing due for review within {args.within} days.")
    return 0


def _ingest(kb: Kb, args: argparse.Namespace) -> int:
    path = Path(args.file).expanduser().resolve()
    original = Original(
        path,
        args.domain,
        args.classification,
        mask_warnings=args.mask_warnings,
        images=args.images,
        origin_url=args.origin or "",
        source_modified=args.source_modified or "",
    )
    lines = ingest(kb, original, args.sheet, args.table)
    print("\n".join(lines))
    return 0


def _capture(kb: Kb, args: argparse.Namespace) -> int:
    author = args.author or user_name(kb.root)
    try:
        text = sys.stdin.buffer.read().decode("utf-8")
    except UnicodeDecodeError as e:
        msg = "capture takes UTF-8 text"
        raise KeelError(msg) from e
    path = capture(kb, text, args.title, author, args.via)
    print(f"captured: {kb.rel(path)}")
    return 0


def _import(kb: Kb, args: argparse.Namespace) -> int:
    wiki = Path(args.wiki).expanduser().resolve()
    if not wiki.is_dir():
        msg = f"no folder {wiki}"
        raise KeelError(msg)
    owner = args.owner or user_name(kb.root)
    importer = Importer(kb, wiki, owner, args.classification, args.domain)
    print("\n".join(importer.build_plan().report()))
    if not args.apply:
        print("Dry run: nothing written. Read the report, then run again with --apply.")
        return 0
    print("\n".join(importer.apply(skip_blocked=args.skip_blocked)))
    return 0


def _mode(kb: Kb, args: argparse.Namespace) -> int:
    if args.to is None:
        print(f"mode: {kb.config.mode}")
        return 0
    print("\n".join(switch_mode(kb, args.to, force=args.force)))
    return 0


def _sync(kb: Kb, args: argparse.Namespace) -> int:
    if args.abort:
        print(sync_abort(kb))
        return 0
    if args.resume:
        print(sync_continue(kb))
        return 0
    lines = sync(kb)
    print("\n".join(lines))
    return 1 if lines[0].startswith("conflict") else 0


def _propose(kb: Kb, args: argparse.Namespace) -> int:
    print(propose(kb, args.branch, args.message, args.summary))
    print(
        f"Next: git push -u origin {args.branch}, then open a pull request (gh pr create --fill)."
    )
    print("If the pull request shows a conflict: run keel sync on this branch, then git push.")
    return 0


def _new(kb: Kb, args: argparse.Namespace) -> int:
    print(kb.rel(new_doc(kb, args.type, args.domain, args.slug)))
    return 0


def _eval(kb: Kb, args: argparse.Namespace) -> int:
    report = run_eval(kb, args.k)
    if report is None:
        print(
            "No eval cases yet. Add questions to evals/golden.jsonl, "
            "see https://reyshazni.github.io/keel-kb/guides/start-your-own-kb/."
        )
        return 0
    if not report.cases:
        print(
            "No questions in evals/golden.jsonl yet. Lines that start with // are comments. "
            'Add one question per line: {"q": "a question", "expect_ids": ["doc-id"]}'
        )
        return 0
    print(
        f"retrieval recall@{args.k}: {report.recall:.0%} ({report.hits}/{report.cases})   "
        f"MRR: {report.mrr:.2f}"
    )
    for miss in report.misses:
        print(f"MISS  {miss.question!r}\n      expected {miss.expected}  got {miss.got}")
        for doc_id in miss.unknown:
            print(f"      unknown id {doc_id}: no doc has it, fix expect_ids")
    return 1 if report.recall < args.min else 0


def _init(args: argparse.Namespace) -> int:
    target = Path(args.folder)
    mode, agents = _init_choices(args)
    written = project.init(target, mode, args.name, demo=args.demo, agents=agents)
    # Build the index now, so search, graph, and sql answer the first question.
    build_index(Kb.load(target))
    ui.ok(f"made {target}", f"{len(written)} files, mode {mode}, agents {', '.join(agents)}")
    ui.info(f"Next: cd {target}, start your agent there, and ask a question")
    ui.info("Check with: keel lint")
    return 0


def _init_choices(args: argparse.Namespace) -> tuple[str, tuple[str, ...]]:
    """Use the flags; ask for the missing ones only in a terminal, else take the defaults."""
    mode, agents = args.mode, args.agents
    if not args.demo and (mode is None or agents is None) and ui.interactive():
        ui.header("keel init", str(Path(args.folder).resolve()))
        if mode is None:
            mode = ui.choose("Mode? git: shared, reviewed. local: personal", MODES, "git")
        if agents is None:
            if mode == "git":
                ui.info(
                    "Shared KB: keep every agent your team uses, so each teammate's agent works"
                )
            agents = ",".join(ui.choose_many("Agents?", AGENTS, AGENTS))
    names = (",".join(AGENTS) if agents is None else agents).split(",")
    unique = tuple(dict.fromkeys(a.strip() for a in names if a.strip()))
    if not unique:
        msg = f"--agents: name at least one of {', '.join(AGENTS)}"
        raise KeelError(msg)
    return mode or "git", unique


def _upgrade(kb: Kb, args: argparse.Namespace) -> int:
    changes = project.upgrade(kb, check=args.check)
    if workspace.is_set_up(kb):
        changes += [
            project.Change(f"../{c.path}", c.old, c.new)
            for c in workspace.workspace(kb, check=args.check)[1]
        ]
    for change in changes:
        print(
            (change.diff() or f"new file: {change.path}")
            if change.new
            else f"removed: {change.path}"
        )
    if not changes:
        print(f"Files keel manages are current for keel {__version__}.")
        return 0
    if args.check:
        print(f"{len(changes)} managed files differ from keel {__version__}. Run: keel upgrade")
        return 1
    print(
        f"updated {len(changes)} files keel manages. Your notes, raw/, and keel.yaml are unchanged."
    )
    return 0


def _workspace(kb: Kb, args: argparse.Namespace) -> int:
    cloned, changes, skipped = workspace.workspace(kb, check=args.check)
    root = kb.home.parent
    for line in skipped:
        ui.warn(f"skipped {line}")
    for name in cloned:
        ui.ok(f"cloned {name}")
    if args.check:
        for change in changes:
            if args.diff:
                print(change.diff() or f"new file: {change.path}")
            else:
                print(f"{'change' if change.old else 'new'}: {change.path}")
        if not changes:
            ui.ok(f"workspace is set up: {root}", "nothing to change")
        return 1 if changes else 0
    ui.ok(f"workspace ready: {root}", f"{len(changes)} files written")
    ui.info(f"Start your agent in {root}: cd {root} && claude (or codex, or agy)")
    return 0


def _hook(args: argparse.Namespace) -> int:
    """Pre-tool hook: exit 2 and stderr block a call, or a deny JSON on stdout for Antigravity."""
    try:
        event = json.load(sys.stdin)
    except ValueError:
        print("keel hook: no JSON on stdin", file=sys.stderr)
        return 1
    try:
        reason, antigravity = _hook_event(event, args.folder)
    except (TypeError, ValueError):
        print("keel hook: unexpected input", file=sys.stderr)
        return 1
    if reason is None:
        return 0
    if antigravity:
        print(json.dumps({"decision": "deny", "reason": f"keel blocked this: {reason}"}))
        return 0
    print(f"keel blocked this: {reason}", file=sys.stderr)
    return 2


def _hook_event(event: object, folder: Path | None) -> tuple[str | None, bool]:
    """Return why the event's tool call must be blocked, and whether it came from Antigravity."""
    if not isinstance(event, dict):
        raise TypeError(event)
    # Antigravity sends toolCall and ignores exit codes, so it gets a JSON decision.
    antigravity = "toolCall" in event
    call = event["toolCall"] if antigravity else event
    if not isinstance(call, dict):
        raise TypeError(call)
    tool = call.get("name" if antigravity else "tool_name") or ""
    tool_input = call.get("args" if antigravity else "tool_input") or {}
    cwd = Path(event.get("cwd") or Path.cwd())
    if not isinstance(tool, str) or not isinstance(tool_input, dict):
        raise TypeError(tool_input)
    return _hook_reason(_hook_folder(folder, cwd), cwd, tool, tool_input), antigravity


def _hook_folder(folder: Path | None, cwd: Path) -> Path | None:
    """Find -C from the agent's cwd or a parent of it, then from keel's own cwd."""
    # Antigravity runs hooks in the folder of hooks.json, and agents cd into code repositories.
    if folder is None:
        return None
    for base in (cwd, *cwd.parents, Path.cwd()):
        if (base / folder / CONFIG).is_file():
            return base / folder
    return cwd / folder


def _hook_reason(
    folder: Path | None, cwd: Path, tool: str, tool_input: dict[str, Any]
) -> str | None:
    try:
        home = find_home(folder or cwd)
    except KeelError:
        return None
    try:
        kb = Kb(home, Config.load(home / CONFIG))
    except (KeelError, ValueError) as e:
        return f"{CONFIG} does not load: {e}. Fix it, then retry"
    return guard.check_tool_call(kb, tool, tool_input, cwd)


def _doctor(args: argparse.Namespace) -> int:
    folder = Path(args.folder).expanduser() if args.folder else None
    text, problems = doctor(Path.cwd(), folder)
    print(text, end="")
    if args.copy:
        tool = copy_to_clipboard(text)
        print(
            f"Copied with {tool}. Paste it in your message." if tool else "No clipboard tool found."
        )
    return 1 if problems else 0


def _hints(args: argparse.Namespace) -> int:
    print(project.hints(args.kind))
    return 0


def _positive(text: str) -> int:
    """Argparse type for a count that must be 1 or more."""
    if not text.isdecimal() or int(text) < 1:
        msg = f"must be a whole number of 1 or more, got '{text}'"
        raise argparse.ArgumentTypeError(msg)
    return int(text)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="keel", description="keel-kb knowledge base CLI")
    parser.add_argument("--version", action="version", version=f"keel {__version__}")
    parser.add_argument(
        "-C", dest="folder", type=Path, help="run as if keel started in this folder"
    )
    commands = parser.add_subparsers(dest="cmd", required=True)

    sub = commands.add_parser("init", help="make a new KB folder")
    sub.add_argument("folder", nargs="?", default=".")
    sub.add_argument("--mode", choices=MODES, help="git (default) or local; asks in a terminal")
    sub.add_argument("--name", help="KB name, default the folder name")
    sub.add_argument("--demo", action="store_true", help="copy the Acme Bikes demo KB")
    sub.add_argument(
        "--agents",
        help="comma list of claude, codex, antigravity (default all); asks in a terminal",
    )
    sub.set_defaults(standalone=_init)

    sub = commands.add_parser(
        "hook", help="write guard hook for Claude Code, Codex, and Antigravity"
    )
    sub.add_argument("event", choices=["pre-tool"])
    sub.set_defaults(standalone=_hook)

    sub = commands.add_parser("doctor", help="offline health report to paste when you ask for help")
    sub.add_argument("--copy", action="store_true", help="also copy the report to the clipboard")
    sub.set_defaults(standalone=_doctor)

    sub = commands.add_parser("hints", help="probe hints for connector cards")
    sub.add_argument("kind", nargs="?", help="postgres, bigquery, grafana, kubernetes, secrets")
    sub.set_defaults(standalone=_hints)

    def command(name: str, run: Command, help_text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text)
        sub.set_defaults(run=run)
        return sub

    _add_query_commands(command)
    _add_upkeep_commands(command)
    return parser


def _add_query_commands(command: Callable[[str, Command, str], argparse.ArgumentParser]) -> None:
    sub = command("search", _search, "find docs (snippets first, cheap)")
    sub.add_argument("query", nargs="+")
    sub.add_argument("-n", type=_positive, default=5)
    sub.add_argument("--domain")
    sub.add_argument("--all", action="store_true", help="include archived")
    sub.add_argument("--json", action="store_true")

    sub = command("get", _get, "read a doc by id or path, optionally one section")
    sub.add_argument("ref")
    sub.add_argument("--section")
    sub.add_argument("--lines", help="e.g. 20:60")
    sub.add_argument("--toc", action="store_true", help="list headings with line numbers and words")

    sub = command("glossary", _glossary, "look up terms and their aliases in every language")
    sub.add_argument("term", nargs="*")

    sub = command(
        "source", _source, "list or show pointer and connector cards for external systems"
    )
    sub.add_argument("ref", nargs="?")
    sub.add_argument(
        "--tool", help="find the connector card for a tool, e.g. postgres; exit 1 if none"
    )

    sub = command("schema", _schema, "list data tables and their columns")
    sub.add_argument("table", nargs="?")

    sub = command("metric", _metric, "a defined metric: show it, or run it for a period")
    sub.add_argument("ref", nargs="+", help="metric id, or a word such as 'sales'")
    sub.add_argument("--from", dest="start", help="period start, YYYY-MM-DD")
    sub.add_argument("--to", dest="end", help="period end, YYYY-MM-DD, exclusive")

    sub = command("sql", _sql, "read-only SQL over ingested Excel/CSV tables")
    sub.add_argument("query", nargs="+")
    sub.add_argument("--limit", type=int, default=SQL_LIMIT)

    sub = command("graph", _graph, "traverse relations: neighbors, path, orphans, export, build")
    sub.add_argument("action", choices=["neighbors", "path", "orphans", "export", "build"])
    sub.add_argument("ref", nargs="?", help="doc id or glossary term")
    sub.add_argument("--to", help="target for `path`")
    sub.add_argument("--depth", type=_positive, default=1)
    sub.add_argument("--rel", choices=sorted([*graph.RELATIONS, "links_to", "mentions"]))
    sub.add_argument(
        "--limit", type=_positive, default=15, help="max nodes expanded per depth level"
    )
    sub.add_argument("--format", choices=["mermaid", "dot", "json"], default="mermaid")


def _add_upkeep_commands(command: Callable[[str, Command, str], argparse.ArgumentParser]) -> None:
    command("index", _index, "regenerate INDEX.md files, kb/index.md, registry.yaml")
    sub = command("lint", _lint, "validate frontmatter, links, raw immutability, PII")
    sub.add_argument(
        "--fix-pii", action="store_true", help="mask matches of mask rules in kb/ docs"
    )

    sub = command(
        "workspace", _workspace, "set up the KB's parent folder as the place to start your agent"
    )
    sub.add_argument("--check", action="store_true", help="list the files it would write")
    sub.add_argument("--diff", action="store_true", help="with --check, show each file's diff")

    sub = command("upgrade", _upgrade, "refresh AGENTS.md, skills, and CI that keel manages")
    sub.add_argument(
        "--check", action="store_true", help="show the diff, change nothing, exit 1 if any"
    )

    sub = command("stale", _stale, "docs due for review")
    sub.add_argument("--within", type=int, default=30)

    sub = command(
        "ingest", _ingest, "store original in raw/, convert to an inbox draft or a DuckDB table"
    )
    sub.add_argument("file")
    sub.add_argument("--domain", required=True)
    sub.add_argument("--classification", default="internal", choices=sorted(CLASSES))
    sub.add_argument("--sheet")
    sub.add_argument("--table")
    sub.add_argument(
        "--images", choices=IMAGE_MODES, default="link", help="link, describe, or drop"
    )
    sub.add_argument("--origin", help="where the file came from, for example its URL")
    sub.add_argument("--source-modified", help="when the origin last changed, ISO date or time")
    sub.add_argument(
        "--mask-warnings",
        action="store_true",
        help="mask IPs, home paths, and emails in the draft; raw/ keeps the original",
    )

    sub = command("capture", _capture, "save the user's exact chat words (stdin) as a raw source")
    sub.add_argument("--title", required=True)
    sub.add_argument("--author", help="who said it. Default: git user.name, else the login name")
    sub.add_argument(
        "--via",
        default="agent chat",
        help='where the text came from. "cmd: <command>" stores command output in raw/cmd/',
    )

    sub = command("import", _import, "move a Karpathy-style LLM wiki into this KB, dry run first")
    sub.add_argument("wiki", help="folder of the old wiki")
    sub.add_argument("--apply", action="store_true", help="write the KB; without it, only report")
    sub.add_argument(
        "--skip-blocked", action="store_true", help="leave out pages with secrets or PII"
    )
    sub.add_argument(
        "--owner", help="owner of every page. Default: git user.name, else the login name"
    )
    sub.add_argument("--classification", default="internal", choices=sorted(CLASSES))
    sub.add_argument("--domain", help="put every page in this domain, instead of one per folder")

    sub = command("mode", _mode, "show the mode, or switch between local and git safely")
    sub.add_argument("to", nargs="?", choices=MODES, help="the mode to switch to")
    sub.add_argument(
        "--force", action="store_true", help="switch to local with commits that are not pushed"
    )

    sub = command("sync", _sync, "git mode: merge the team's latest KB into this branch")
    stop = sub.add_mutually_exclusive_group()
    stop.add_argument("--continue", dest="resume", action="store_true", help="after a conflict")
    stop.add_argument("--abort", action="store_true", help="undo a sync that stopped")

    sub = command("propose", _propose, "git mode: commit KB changes on a new branch for review")
    sub.add_argument("--branch", required=True, help="new branch name, for example kb/refund-limit")
    sub.add_argument("--message", default="docs: update knowledge base")
    sub.add_argument(
        "--summary",
        action="append",
        help="one plain line per change for the reviewer, repeatable. Goes in the commit body",
    )

    sub = command("new", _new, "create a doc from a template with a stable id")
    sub.add_argument("type", help=DOC_TYPES)
    sub.add_argument("--domain", help="the doc's domain. Without it, keel lists the domains")
    sub.add_argument("--slug", required=True)

    sub = command("eval", _eval, "retrieval regression test on evals/golden.jsonl (no LLM tokens)")
    sub.add_argument("-k", type=_positive, default=5)
    sub.add_argument("--min", type=float, default=0.8)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        standalone: Standalone | None = getattr(args, "standalone", None)
        if standalone is not None:
            return standalone(args)
        run: Command = args.run
        return run(Kb.load(args.folder), args)
    except KeelError as e:
        ui.err("error", str(e))
        return e.code
    except (OSError, UnicodeError) as e:
        ui.err("error", str(e))
        return 1
