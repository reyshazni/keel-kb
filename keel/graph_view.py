"""One offline HTML page that draws the KB graph, with its gaps, health, and growth."""

import json
import re
from pathlib import Path
from typing import Any

from keel import git
from keel.graph import RELATIONS, WIKILINK, Graph, Node, build_graph
from keel.kb import Doc, Kb, today

_ASSETS = Path(__file__).parent / "assets"
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def write_view(kb: Kb) -> Path:
    """Write .index/graph.html from the docs and return its path."""
    docs = [d for d in kb.docs() if d.id]
    payload = view_data(kb, docs, build_graph(kb, docs))
    # Escape "<" so no value in the data can close the script tag.
    data = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    page = (_ASSETS / "graph.html").read_text(encoding="utf-8")
    vendor = (_ASSETS / "vendor" / "force-graph.min.js").read_text(encoding="utf-8")
    page = page.replace("/*KEEL_DATA*/", data, 1).replace("/*FORCE_GRAPH*/", vendor, 1)
    kb.index_dir.mkdir(exist_ok=True)
    out = kb.index_dir / "graph.html"
    out.write_text(page, encoding="utf-8")
    return out


def view_data(kb: Kb, docs: list[Doc], graph: Graph) -> dict[str, Any]:
    """Return the page data: nodes with their panel fields, links, and missing link targets."""
    added = _added_dates(kb)
    by_id = {d.id: d for d in docs}
    nodes = [
        _node(node_id, node, by_id.get(node_id), added) for node_id, node in graph["nodes"].items()
    ]
    links = [{"source": s, "target": d, "rel": r} for s, r, d in graph["edges"]]
    for target, wanted_by in _ghosts(docs, graph).items():
        nodes.append({"id": target, "kind": "ghost", "title": target, "wantedBy": wanted_by})
        links += [{"source": src, "target": target, "rel": "wants"} for src in wanted_by]
    return {"name": kb.config.name, "today": today().isoformat(), "nodes": nodes, "links": links}


def _ghosts(docs: list[Doc], graph: Graph) -> dict[str, list[str]]:
    """Map each link target with no note to the ids that link to it."""
    ghosts: dict[str, list[str]] = {}
    for doc in docs:
        for target in sorted(_wanted(doc) - graph["nodes"].keys()):
            ghosts.setdefault(target, []).append(doc.id)
    return dict(sorted(ghosts.items()))


def _node(node_id: str, node: Node, doc: Doc | None, added: dict[str, str]) -> dict[str, Any]:
    base = {"id": node_id, **node}
    if doc is None:
        return base
    return base | {
        "owner": doc.field("owner"),
        "sources": doc.items("sources"),
        "aliases": len(doc.items("aliases")),
        "reviewed": _date(doc.field("last_reviewed")),
        "reviewBy": _date(doc.field("review_by")),
        "added": added.get(node["path"]) or _date(doc.field("last_reviewed")),
    }


def _wanted(doc: Doc) -> set[str]:
    """Ids the doc links to or relates to, found or not."""
    return {*WIKILINK.findall(doc.body), *(t for r in RELATIONS for t in doc.items(r))} - {doc.id}


def _date(value: str) -> str:
    return value[:10] if _DATE.match(value[:10]) else ""


def _added_dates(kb: Kb) -> dict[str, str]:
    """Map each path under kb/ to the date git first saw it. Empty outside git."""
    if not git.succeeds(kb.root, "rev-parse", "--git-dir"):
        return {}
    out = git.run(kb.root, "log", "--diff-filter=A", "--format=@%as", "--name-only", "--", "kb")
    added: dict[str, str] = {}
    day = ""
    for line in out.stdout.splitlines():
        if line.startswith("@"):
            day = line[1:]
        elif line:
            # git log runs newest first, so the last date seen for a path is its first add.
            added[line] = day
    prefix = git.output(kb.root, "rev-parse", "--show-prefix").strip()
    return {path.removeprefix(prefix): day for path, day in added.items()}
