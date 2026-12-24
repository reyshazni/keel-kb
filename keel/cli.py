"""The `keel` command line: parse arguments, call the library, print for humans and agents."""

import argparse
import json
import re
import sys
import webbrowser
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import NamedTuple, TextIO

from keel import __version__, db, graph, graph_view, guard, project, ui, workspace
from keel.agents import AGENTS, agents_named
from keel.connectors import is_connector
from keel.doctor import copy_to_clipboard, doctor
from keel.errors import KeelError
from keel.evals import run_eval
from keel.importer import Importer
from keel.index import build_index
from keel.ingest import IMAGE_MODES, Original, capture, ingest
from keel.kb import EXTERNAL_SOURCE, MODES, PUBLISH, Doc, Kb, user_name
from keel.lint import CLASSES, fix_pii, lint, stale
from keel.metrics import bind_period, by_dimension, check_period, match_metrics, metric_query
from keel.migrate import migrate
from keel.mode import switch_mode
from keel.move import move
from keel.propose import propose
from keel.scaffold import new_doc
from keel.search import Hit, search_many
from keel.sync import sync, sync_abort, sync_continue
from keel.text import fold
from keel.wsplan.checks import findings

Command = Callable[[Kb, argparse.Namespace], int]
Standalone = Callable[[argparse.Namespace], int]
AddCommand = Callable[[str, Command, str], argparse.ArgumentParser]
AddStandalone = Callable[[str, Standalone, str], argparse.ArgumentParser]
SQL_LIMIT = 200
CHARS_PER_TOKEN = 4
AMBIGUOUS = 2
MAX_HEADING_LEVEL = 6
BINARY_PROBE_BYTES = 8192
DOC_TYPES = "note | metric | sop | policy | guide | faq | reference | decision | source | connector"


class Period(NamedTuple):
    start: str | None
    end: str | None


Reading = tuple[str, str]  # what the question is taken to mean, and the number for it


def _search(kb: Kb, args: argparse.Namespace) -> int:
    queries = [" ".join(args.query), *args.also]
    hits = search_many(kb, queries, n=args.n, domain=args.domain, include_inactive=args.all)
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
        _print_hit(hit)
    if all(hit.weak for hit in hits):
        print(
            "All matches are weak. Read kb/index.md: a note can use other words. "
            "If nothing answers the question, answer 'Not in the KB'."
        )
    return 0


def _print_hit(hit: Hit) -> None:
    flag = "" if hit.status in {"active", ""} else f"  [{hit.status.upper()}]"
    flag += "  [weak]" if hit.weak else ""
    print(f"[{hit.score}] {hit.id}  {hit.path}{flag}")
    print(f"    {hit.title} : {hit.summary}")
    for snippet in hit.snippets:
        under = f" [{snippet.heading}]" if snippet.heading else ""
        print(f"    L{snippet.line}{under}: {snippet.text}")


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
    return [(start, _section_end(headings, start, level, len(lines))) for start, level in found]


def _section_end(headings: list[tuple[int, int, str]], start: int, level: int, last: int) -> int:
    """Return the line before the next heading of the same or a higher level, else the last."""
    return next((i - 1 for i, lv, _ in headings if i > start and lv <= level), last)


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
    lines = doc.text.splitlines()
    if args.toc:
        _print_toc(kb, doc, lines)
        return 0
    sections = _sections(lines, args.section) if args.section else []
    start, end = sections[0] if sections else _line_range(lines, args.lines)
    shown = lines[start - 1 : end]
    tokens = _tokens("\n".join(shown))
    print(f"# {kb.show(doc.path)}  (lines {start}-{end} of {len(lines)}, ~{tokens} tokens)")
    if len(sections) > 1:
        others = ", ".join(f"--lines {s}:{e}" for s, e in sections[1:])
        print(f"# note: {len(sections)} headings match, this is the first. Others: {others}")
    _print_sources(kb, doc)
    for line in shown:
        print(line)
    return 0


def _print_toc(kb: Kb, doc: Doc, lines: list[str]) -> None:
    words, tokens = len(doc.body.split()), _tokens(doc.text)
    print(f"# {kb.show(doc.path)}  ({len(lines)} lines, {words} words, ~{tokens} tokens)")
    print("\n".join(_toc(lines)))


def _print_sources(kb: Kb, doc: Doc) -> None:
    sources = doc.items("sources")
    if sources:
        cited = (s if EXTERNAL_SOURCE.match(s) else kb.show(kb.root / s) for s in sources)
        print("# sources: " + ", ".join(cited))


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
        return _print_connector(kb, cards, args.tool)
    if args.ref:
        path = kb.resolve(args.ref)
        if path is None:
            msg = f"no source card '{args.ref}'"
            raise KeelError(msg)
        print(path.read_text(encoding="utf-8"))
        return 0
    _print_cards(cards)
    return 0


def _print_connector(kb: Kb, cards: list[Doc], tool: str) -> int:
    """Print the connector cards for a tool; exit 1 and point to kb-connect when none exists."""
    hits = [d for d in cards if is_connector(d.meta) and tool.lower() in d.field("tool").lower()]
    if not hits:
        print(
            f"No connector card for '{tool}'. Before you use this connector, run the "
            "kb-connect skill (.agents/skills/kb-connect/SKILL.md) to probe it and write "
            "its card."
        )
        return 1
    for doc in hits:
        print(f"# {kb.show(doc.path)}")
        print(doc.text)
    return 0


def _print_cards(cards: list[Doc]) -> None:
    if not cards:
        print("No source cards yet (kb/sources/).")
    for doc in cards:
        tool = f" | tool: {doc.field('tool')}" if is_connector(doc.meta) else ""
        print(
            f"{doc.id}  [{doc.field('classification')}] "
            f"{doc.field('title')} : {doc.field('summary')}"
            f" | system: {doc.field('system', '?')} | where: {doc.field('location', '?')}{tool}"
        )


def _schema(kb: Kb, args: argparse.Namespace) -> int:
    for doc in kb.docs():
        if doc.type == "data-dictionary" and args.table in {None, doc.field("table")}:
            print(f"{doc.id}  table={doc.field('table')}  [{doc.status}] {doc.field('summary')}")
    for table, columns in db.tables(kb):
        if args.table in {None, table}:
            print(f"\n{table}: " + ", ".join(f"{name} {kind}" for name, kind in columns))
    return 0


def _print_select(kb: Kb, query: str, limit: int) -> list[tuple[object, ...]]:
    columns, rows = db.run_select(kb, query, limit)
    print("\t".join(columns))
    for row in rows:
        print("\t".join("" if v is None else str(v) for v in row))
    print(f"({len(rows)} rows, limit {limit})", file=sys.stderr)
    return rows


def _sql(kb: Kb, args: argparse.Namespace) -> int:
    query = " ".join(args.query)
    _print_select(kb, query, args.limit)
    words = set(re.findall(r"\w+", query.casefold()))
    cards = [d for d in kb.docs() if d.field("table").casefold() in words]
    if cards:
        _print_cite(kb, cards, sys.stderr)
    return 0


def _print_cite(kb: Kb, docs: list[Doc], out: TextIO | None = None) -> None:
    """Print markdown links to every doc a number comes from, ready to paste."""
    links = ", ".join(f"[`{d.id}`]({kb.show(d.path)})" for d in docs)
    print(f"# cite all of these with the number: {links}", file=out)


def _metric(kb: Kb, args: argparse.Namespace) -> int:
    check_period(args.start, args.end)
    ref = " ".join(args.ref)
    match = match_metrics(kb, ref)
    found = match.docs
    if not found:
        msg = f"no metric matches '{ref}'. List them with: keel search metric"
        raise KeelError(msg)
    if len(found) > 1 and not (args.start and args.end):
        print("More than one metric matches. Run each with --from and --to, or name one:")
        for doc in found:
            print(f"  {doc.id}  : {doc.field('summary')}")
        return AMBIGUOUS
    readings: list[Reading] = []
    for doc in found:
        readings += _print_metric(kb, doc, Period(args.start, args.end), match.extra)
    _print_readings(readings, match.extra)
    return 0


def _print_readings(readings: list[Reading], extra: list[str]) -> None:
    """List each reading of the question with its number, and say whether they disagree."""
    if len(readings) <= 1:
        return
    # A reading that ignores a word of the question is less plausible, so it goes last.
    named = {_value_of(label) for label, _ in readings} - {""}
    ranked = sorted(readings, key=lambda r: len(named - {_value_of(r[0])}))
    print("# Readings of the question, the one that uses the most of its words first:")
    for label, value in ranked:
        missed = sorted(named - {_value_of(label)})
        note = f"  (leaves out: {', '.join(missed)})" if missed else ""
        print(f"#   {label}: {value}{note}")
    if len({value for _, value in readings}) > 1:
        print(
            "# The readings give different numbers. Lead with the first reading, then the "
            "others, then ask the user one short question."
        )
    else:
        print("# Every reading gives the same number. Answer it, with no question.")
    for word in extra:
        if not any(f"= {word}" in label.casefold() for label, _ in readings):
            print(f"# '{word}' names no metric and no value of a dimension.")


def _value_of(label: str) -> str:
    """Return the dimension value a reading filters on, such as store, or empty for everything."""
    return fold(label.split("= ", 1)[1]) if "= " in label else ""


def _print_metric(kb: Kb, doc: Doc, period: Period, extra: list[str]) -> list[Reading]:
    """Print the metric's header, then its query, or its rows when the period is complete."""
    start, end = period
    engine, query = doc.field("engine"), metric_query(doc.body)
    print(f"# metric {doc.id} ({doc.field('title')}), unit: {doc.field('unit')}, engine: {engine}")
    print(f"# {doc.field('summary')}")
    print(f"# doc: {kb.show(doc.path)}")
    docs = kb.by_id()
    _print_cite(kb, [doc] + [docs[card] for card in doc.items("uses") if card in docs])
    if engine != "keel-sql":
        print("# This metric is answered outside the KB. Run the query below there:")
        for card in doc.items("uses"):
            print(f"#   see pointer card: keel source {card}")
        print(bind_period(query, start, end) if start and end else query)
        return []
    if not (start and end):
        print(query)
        print(
            "# Add --from YYYY-MM-DD --to YYYY-MM-DD to run it. --to is exclusive.", file=sys.stderr
        )
        return []
    print(f"# period: {start} to {end} (end exclusive)")
    bound = bind_period(query, start, end)
    rows = _print_select(kb, bound, SQL_LIMIT)
    total = [(f"{doc.id}, everything", str(rows[0][0]))] if rows else []
    return total + _print_breakdowns(kb, doc, bound, extra)


def _print_breakdowns(kb: Kb, doc: Doc, query: str, extra: list[str]) -> list[Reading]:
    """Print the metric per dimension; return the rows whose value the question names."""
    named: list[Reading] = []
    for dimension in doc.items("dimensions"):
        grouped = by_dimension(query, dimension)
        if grouped:
            print(f"# by {dimension}:")
            rows = _print_select(kb, grouped, SQL_LIMIT)
            named += [
                (f"{doc.id}, {dimension} = {row[0]}", str(row[1]))
                for row in rows
                if fold(str(row[0])) in extra
            ]
    print(
        "# If the question names a channel, product, or team, answer with its row above. "
        "If no row fits, add a where clause to this query and run it with keel sql:"
    )
    print(f"# {' '.join(query.split())}")
    return named


def _graph(kb: Kb, args: argparse.Namespace) -> int:
    if args.action == "build":
        built = graph.build_graph(kb, kb.docs())
        graph.save_graph(kb, built)
        print(f"graph: {len(built['nodes'])} nodes, {len(built['edges'])} edges")
        return 0
    if args.action == "view":
        return _graph_view(kb, args)
    loaded = graph.load_graph(kb)
    if args.action in {"neighbors", "path"}:
        print(_graph_walk(kb, loaded, args))
    elif args.action == "orphans":
        print("\n".join(graph.orphans(loaded)) or "No orphan docs.")
    elif args.format == "json":
        print(json.dumps(loaded, ensure_ascii=False, indent=1))
    else:
        export = graph.to_mermaid if args.format == "mermaid" else graph.to_dot
        print("\n".join(export(loaded)))
    return 0


def _graph_view(kb: Kb, args: argparse.Namespace) -> int:
    if args.save:
        page = graph_view.write_view(kb)
        print(page)
        _open(page.as_uri())
        return 0
    server = graph_view.serve(kb, args.port)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"graph view: {url} (live, Ctrl-C to stop)", flush=True)
    _open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
    return 0


def _open(url: str) -> None:
    # Open the page only for a person at a terminal, never in CI or for an agent.
    if sys.stdout.isatty():
        webbrowser.open(url)


def _graph_walk(kb: Kb, loaded: graph.Graph, args: argparse.Namespace) -> str:
    """Answer `neighbors` or `path` from a start node."""
    if not args.ref:
        msg = "usage: keel graph neighbors <id|term> [--depth 2] [--rel depends_on]"
        raise KeelError(msg)
    if args.action == "path" and not args.to:
        msg = "usage: keel graph path <from> --to <to>"
        raise KeelError(msg)
    start = graph.find_node(kb, loaded, args.ref)
    if args.action == "neighbors":
        return "\n".join(graph.neighbors(loaded, start, args.depth, args.rel, args.limit))
    goal = graph.find_node(kb, loaded, args.to)
    steps = graph.shortest_path(loaded, start, goal)
    return "\n".join(steps) if steps else f"No path between {start} and {goal}."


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
    for warning in findings.warnings if args.warnings else []:
        print(f"WARN  {warning}")
    for error in findings.errors:
        print(f"ERROR {error}")
    hidden = " (keel lint --warnings lists them)" if findings.warnings and not args.warnings else ""
    print(
        f"lint: {findings.docs} docs, {len(findings.errors)} errors, "
        f"{len(findings.warnings)} warnings{hidden}"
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


def _migrate(kb: Kb, _: argparse.Namespace) -> int:
    changes = migrate(kb)
    print("\n".join(changes) if changes else "keel.yaml and the KB folder use the current keys.")
    return 0


def _sync(kb: Kb, args: argparse.Namespace) -> int:
    if args.abort:
        print(sync_abort(kb))
        return 0
    if args.resume:
        print(sync_continue(kb))
        return 0
    result = sync(kb)
    print("\n".join(result.lines))
    return 1 if result.stopped else 0


def _propose(kb: Kb, args: argparse.Namespace) -> int:
    print(propose(kb, args.branch, args.message, args.summary))
    if kb.config.publish == "pr":
        print(
            f"Next: git push -u origin {args.branch}, then open a pull request "
            "(gh pr create --fill)."
        )
        print("If the pull request shows a conflict: run keel sync on this branch, then git push.")
    return 0


def _new(kb: Kb, args: argparse.Namespace) -> int:
    print(kb.rel(new_doc(kb, args.type, args.domain, args.slug)))
    return 0


def _move(kb: Kb, args: argparse.Namespace) -> int:
    try:
        for ref in args.ref:
            old, new = move(kb, ref, args.domain)
            print(f"moved {kb.rel(old)} to {kb.rel(new)}")
    finally:  # docs moved before an error still need fresh indexes
        build_index(kb)
    print("Indexes rebuilt. The ids did not change, so every link still works.")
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
    publish = _ask_publish(args, mode)
    kept = project.kept_files(target)
    replace = _ask_replace(kept)
    written = project.init(target, mode, args.name, demo=args.demo, agents=agents)
    written += project.replace_starters(target, replace)
    if publish != "pr":
        project.set_publish(target, publish)
    # Build the index now, so search, graph, and sql answer the first question.
    build_index(Kb.load(target))
    ui.ok(f"made {target}", f"{len(written)} files, mode {mode}, agents {', '.join(agents)}")
    for rel in (r for r in kept if r not in replace):
        again = " To use keel's, delete it and run keel upgrade." if _is_starter(rel) else ""
        ui.warn(f"kept your {rel}: it existed, so keel did not write its own.{again}")
    ui.info(f"Next: cd {target}, start your agent there, and ask a question")
    ui.info("Check with: keel lint")
    return 0


def _is_starter(rel: str) -> bool:
    """Tell README.md and AGENTS.local.md, which keel can write again, from user content."""
    return rel in project.WRITE_ONCE


def _ask_publish(args: argparse.Namespace, mode: str) -> str:
    """Use --publish; in a terminal, ask how a git-mode KB sends approved changes."""
    if args.publish or args.demo or mode != "git" or not ui.interactive():
        return args.publish or "pr"
    question = (
        "Approved changes: pr (a branch for review) or push (straight to the default branch)?"
    )
    return ui.choose(question, PUBLISH, "pr")


def _ask_replace(kept: list[str]) -> tuple[str, ...]:
    """In a terminal, ask for each kept README.md or AGENTS.local.md: keep it, or use keel's."""
    if not ui.interactive():
        return ()
    question = "{} exists. Keep yours, or replace it with keel's starter?"
    return tuple(
        rel
        for rel in kept
        if _is_starter(rel)
        and ui.choose(question.format(rel), ("keep", "replace"), "keep") == "replace"
    )


def _init_choices(args: argparse.Namespace) -> tuple[str, tuple[str, ...]]:
    """Use the flags; ask for the missing ones only in a terminal, else take the defaults."""
    mode, agents = args.mode, args.agents
    if not args.demo and (mode is None or agents is None) and ui.interactive():
        ui.header("keel init", str(Path(args.folder).resolve()))
        if mode is None:
            mode = ui.choose("Mode? git: shared, reviewed. local: personal", MODES, "git")
        if agents is None:
            agents = _ask_agents(mode)
    return mode or "git", _agent_names(agents)


def _ask_agents(mode: str) -> str:
    if mode == "git":
        ui.info("Shared KB: keep every agent your team uses, so each teammate's agent works")
    return ",".join(ui.choose_many("Agents?", AGENTS, AGENTS))


def _agent_names(agents: str | None) -> tuple[str, ...]:
    """Parse a comma list of agents without blanks or repeats; None means every agent."""
    names = (",".join(AGENTS) if agents is None else agents).split(",")
    unique = tuple(dict.fromkeys(a.strip() for a in names if a.strip()))
    if not unique:
        msg = f"--agents: name at least one of {', '.join(AGENTS)}"
        raise KeelError(msg)
    return unique


def _upgrade(kb: Kb, args: argparse.Namespace) -> int:
    set_up = workspace.is_set_up(kb)
    if set_up:
        workspace.plan(kb)  # refuses before project.upgrade writes any KB file
    changes = project.upgrade(kb, check=args.check)
    if set_up:
        run = workspace.workspace(kb, check=args.check)
        changes += [project.Change(f"../{c.path}", c.old, c.new, c.backup) for c in run.changes]
        _report(kb, run)
    for change in changes:
        if args.check and change.backup:
            print(f"{_kind(change)}: {change.path}")
        print(_diff(change))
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


def _printable(text: str) -> str:
    """Show a byte that is not UTF-8 as an escape, so printing cannot fail. Never use it to write."""
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def _diff(change: project.Change) -> str:
    if not change.new:
        return f"removed: {change.path}"
    return _printable(change.diff()) or f"new file: {change.path}"


def _workspace(kb: Kb, args: argparse.Namespace) -> int:
    run = workspace.workspace(kb, check=args.check)
    changes = run.changes
    root = kb.home.parent
    for line in run.skipped:
        ui.warn(f"skipped {line}")
    for name in run.cloned:
        ui.ok(f"cloned {name}")
    _report(kb, run)
    if args.check:
        return _workspace_check(root, changes, diff=args.diff)
    ui.ok(f"workspace ready: {root}", f"{len(changes)} files written")
    first, *others = (agent.binary for agent in agents_named(kb.config.agents))
    alternatives = f" (or {', or '.join(others)})" if others else ""
    ui.info(f"Start your agent in {root}: cd {root} && {first}{alternatives}")
    return 0


def _report(kb: Kb, run: workspace.Run) -> None:
    """Print each backup keel made, each note for the user, and each problem in the workspace."""
    for path in run.backups:
        ui.info(f"backup made: {path}")
    for note in run.notes:
        ui.info(note)
    # A block that is missing or changed is a change in the list already, and the run fixes it.
    for text, fix in findings(kb):
        if not fix:
            ui.warn(text)


def _workspace_check(root: Path, changes: list[project.Change], *, diff: bool) -> int:
    """List the files the workspace would write; exit 1 if there is any."""
    for change in changes:
        print(_diff(change) if diff else f"{_kind(change)}: {change.path}")
    if not changes:
        ui.ok(f"workspace is set up: {root}", "nothing to change")
    return 1 if changes else 0


def _kind(change: project.Change) -> str:
    if not change.new:
        return "removed"
    if change.backup:
        return "change (backup would be made)"
    return "change" if change.old else "new"


def _hook(args: argparse.Namespace) -> int:
    """Pre-tool hook: exit 2 and stderr block a call, or a deny JSON on stdout for Antigravity."""
    try:
        event = json.load(sys.stdin)
    except ValueError:
        print("keel hook: no JSON on stdin", file=sys.stderr)
        return 1
    try:
        reason, antigravity = guard.decide(event, args.folder)
    except (TypeError, ValueError):
        print("keel hook: unexpected input", file=sys.stderr)
        return 1
    return 0 if reason is None else _block(reason, antigravity=antigravity)


def _block(reason: str, *, antigravity: bool) -> int:
    """Block the call: a deny JSON for Antigravity, else the reason on stderr and exit 2."""
    blocked = f"keel blocked this: {reason}"
    if antigravity:
        print(json.dumps({"decision": "deny", "reason": blocked}))
        return 0
    print(blocked, file=sys.stderr)
    return guard.BLOCKED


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

    def standalone(name: str, run: Standalone, help_text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text)
        sub.set_defaults(standalone=run)
        return sub

    def command(name: str, run: Command, help_text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text)
        sub.set_defaults(run=run)
        return sub

    _add_setup_commands(standalone)
    _add_read_commands(command)
    _add_data_commands(command)
    _add_upkeep_commands(command)
    _add_intake_commands(command)
    _add_git_commands(command)
    _add_doc_commands(command)
    return parser


def _add_setup_commands(standalone: AddStandalone) -> None:
    sub = standalone("init", _init, "make a new KB folder")
    sub.add_argument("folder", nargs="?", default=".")
    sub.add_argument("--mode", choices=MODES, help="git (default) or local; asks in a terminal")
    sub.add_argument("--name", help="KB name, default the folder name")
    sub.add_argument("--demo", action="store_true", help="copy the Acme Bikes demo KB")
    sub.add_argument(
        "--publish", choices=PUBLISH, help="git mode: pr (default) or push; asks in a terminal"
    )
    sub.add_argument(
        "--agents",
        help=f"comma list of {', '.join(AGENTS)} (default all); asks in a terminal",
    )

    sub = standalone("hook", _hook, "write guard hook for Claude Code, Codex, and Antigravity")
    sub.add_argument("event", choices=["pre-tool"])

    sub = standalone("doctor", _doctor, "offline health report to paste when you ask for help")
    sub.add_argument("--copy", action="store_true", help="also copy the report to the clipboard")

    sub = standalone("hints", _hints, "probe hints for connector cards")
    sub.add_argument("kind", nargs="?", help="postgres, bigquery, grafana, kubernetes, secrets")


def _add_read_commands(command: AddCommand) -> None:
    sub = command("search", _search, "find docs (snippets first, cheap)")
    sub.add_argument("query", nargs="+")
    sub.add_argument(
        "--also",
        action="append",
        default=[],
        metavar="QUERY",
        help="another query in other words; results are merged (repeatable)",
    )
    sub.add_argument(
        "-n", type=_positive, help="hits to show (default: search.results in keel.yaml)"
    )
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


def _add_data_commands(command: AddCommand) -> None:
    sub = command("schema", _schema, "list data tables and their columns")
    sub.add_argument("table", nargs="?")

    sub = command("metric", _metric, "a defined metric: show it, or run it for a period")
    sub.add_argument("ref", nargs="+", help="metric id, or a word such as 'sales'")
    sub.add_argument("--from", dest="start", help="period start, YYYY-MM-DD")
    sub.add_argument("--to", dest="end", help="period end, YYYY-MM-DD, exclusive")

    sub = command("sql", _sql, "read-only SQL over ingested Excel/CSV tables")
    sub.add_argument("query", nargs="+")
    sub.add_argument("--limit", type=int, default=SQL_LIMIT)

    sub = command(
        "graph", _graph, "traverse relations: neighbors, path, orphans, export, build, view"
    )
    sub.add_argument("action", choices=["neighbors", "path", "orphans", "export", "build", "view"])
    sub.add_argument("ref", nargs="?", help="doc id or glossary term")
    sub.add_argument("--to", help="target for `path`")
    sub.add_argument("--depth", type=_positive, default=1)
    sub.add_argument("--rel", choices=sorted([*graph.RELATIONS, "links_to", "mentions"]))
    sub.add_argument(
        "--limit", type=_positive, default=15, help="max nodes expanded per depth level"
    )
    sub.add_argument("--format", choices=["mermaid", "dot", "json"], default="mermaid")
    sub.add_argument("--port", type=_positive, default=17072, help="port for `view`")
    sub.add_argument(
        "--save", action="store_true", help="`view` writes one offline file instead of serving"
    )


def _add_upkeep_commands(command: AddCommand) -> None:
    command("index", _index, "regenerate INDEX.md files, kb/index.md, registry.yaml")
    sub = command("lint", _lint, "validate frontmatter, links, raw immutability, masked data")
    sub.add_argument(
        "--mask",
        "--fix-pii",
        dest="fix_pii",
        action="store_true",
        help="mask matches of mask rules in kb/ docs",
    )
    sub.add_argument(
        "--warnings", action="store_true", help="list each warning, not only the count"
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


def _add_intake_commands(command: AddCommand) -> None:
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


def _add_git_commands(command: AddCommand) -> None:
    sub = command("mode", _mode, "show the mode, or switch between local and git safely")
    sub.add_argument("to", nargs="?", choices=MODES, help="the mode to switch to")
    sub.add_argument(
        "--force", action="store_true", help="switch to local with commits that are not pushed"
    )

    command("migrate", _migrate, "rewrite keel.yaml keys and folders from keel 0.0.x")

    sub = command("sync", _sync, "git mode: merge the team's latest KB into this branch")
    stop = sub.add_mutually_exclusive_group()
    stop.add_argument("--continue", dest="resume", action="store_true", help="after a conflict")
    stop.add_argument("--abort", action="store_true", help="undo a sync that stopped")

    sub = command(
        "propose", _propose, "git mode: send KB changes as a branch for review, or push them"
    )
    sub.add_argument(
        "--branch", help="new branch name when publish is pr, for example kb/refund-limit"
    )
    sub.add_argument("--message", default="docs: update knowledge base")
    sub.add_argument(
        "--summary",
        action="append",
        help="one plain line per change for the reviewer, repeatable. Goes in the commit body",
    )


def _add_doc_commands(command: AddCommand) -> None:
    sub = command("new", _new, "create a doc from a template with a stable id")
    sub.add_argument("type", help=DOC_TYPES)
    sub.add_argument("--domain", help="the doc's domain. Without it, keel lists the domains")
    sub.add_argument("--slug", required=True)

    sub = command("move", _move, "move docs to another domain; ids and links stay")
    sub.add_argument("ref", nargs="+", help="doc ids or paths")
    sub.add_argument("--domain", required=True, help="the new domain, listed in keel.yaml")

    sub = command("eval", _eval, "for keel developers: search recall on evals/golden.jsonl")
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
