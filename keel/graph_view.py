"""One offline HTML page that draws the KB graph, with its gaps, health, and growth."""

import hashlib
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from keel import git
from keel.errors import KeelError
from keel.graph import RELATIONS, WIKILINK, Graph, Node, build_graph
from keel.kb import Doc, Kb, today

_ASSETS = Path(__file__).parent / "assets"
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PORT_TRIES = 20


def write_view(kb: Kb) -> Path:
    """Write .index/graph.html, one offline page, and return its path."""
    kb.index_dir.mkdir(exist_ok=True)
    out = kb.index_dir / "graph.html"
    out.write_text(render_page(page_data(kb)), encoding="utf-8")
    return out


def page_data(kb: Kb) -> dict[str, Any]:
    """Return the page data for the KB as it is on disk now, with its version."""
    docs = [d for d in kb.docs() if d.id]
    return view_data(kb, docs, build_graph(kb, docs)) | {"version": data_version(kb)}


def render_page(data: dict[str, Any]) -> str:
    # Escape "<" so no value in the data can close the script tag.
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    page = (_ASSETS / "graph.html").read_text(encoding="utf-8")
    vendor = (_ASSETS / "vendor" / "force-graph.min.js").read_text(encoding="utf-8")
    return page.replace("/*KEEL_DATA*/", text, 1).replace("/*FORCE_GRAPH*/", vendor, 1)


def data_version(kb: Kb) -> str:
    """Return a short hash that changes when a note is added, edited, moved, or deleted."""
    digest = hashlib.sha1(usedforsecurity=False)
    for path in sorted(kb.kb.rglob("*.md")):
        stat = path.stat()
        digest.update(f"{path}:{stat.st_mtime_ns}:{stat.st_size};".encode())
    # The date changes which notes are past review, so a new day is a new version.
    digest.update(today().isoformat().encode())
    return digest.hexdigest()[:12]


def serve(kb: Kb, port: int) -> ThreadingHTTPServer:
    """Return a server on 127.0.0.1 for the live page, on port or the next free one."""
    handler = _handler(kb)
    for candidate in range(port, port + _PORT_TRIES):
        try:
            return ThreadingHTTPServer(("127.0.0.1", candidate), handler)
        except OSError:
            continue
    msg = f"no free port from {port} to {port + _PORT_TRIES - 1}. Pass another with --port"
    raise KeelError(msg)


def _answer(kb: Kb, path: str) -> tuple[str, str] | None:
    """Return (content type, body) for a path of the live page, or None."""
    if path == "/":
        return "text/html", render_page(page_data(kb))
    if path == "/version":
        return "text/plain", data_version(kb)
    if path == "/data.json":
        return "application/json", json.dumps(page_data(kb))
    return None


def _handler(kb: Kb) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            answer = _answer(kb, self.path.split("?")[0])
            if answer is None:
                self.send_error(404)
                return
            kind, body = answer
            raw = body.encode()
            self.send_response(200)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *_: object) -> None:
            """Keep the terminal quiet. A poll every two seconds is not news."""

    return Handler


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
