"""Doc graph: typed frontmatter relations, [[id]] links, and glossary-term mentions."""

import json
import re
from collections import deque
from collections.abc import Iterable, Iterator
from typing import Any, TypedDict

from keel.errors import KeelError
from keel.kb import Doc, GlossaryRow, Kb
from keel.text import word_pattern

# Typed relations, frontmatter lists of doc ids; edges point from this doc to the listed ids.
RELATIONS = {
    "related": "related to",
    "depends_on": "requires (do/know this first)",
    "part_of": "is a step/part of",
    "next": "is followed by",
    "uses": "uses source/table",
    "supersedes": "replaces",
    "superseded_by": "replaced by",
    "contradicts": "conflicts with, until a person decides",
}
WIKILINK = re.compile(r"\[\[([a-z0-9-]+)(?:\|[^\]]*)?\]\]")
_MIN_TERM_CHARS = 2
_GLOSSARY = "kb/glossary.md"


Edge = tuple[str, str, str]


class Node(TypedDict):
    kind: str
    title: str
    summary: str
    status: str
    domain: str
    path: str


class Graph(TypedDict):
    nodes: dict[str, Node]
    edges: list[Edge]


def build_graph(kb: Kb, docs: list[Doc]) -> Graph:
    with_id = [d for d in docs if d.id]
    nodes = {d.id: _doc_node(kb, d) for d in with_id}
    edges = _link_edges(with_id, nodes)
    glossary_id = next((i for i, n in nodes.items() if n["path"] == _GLOSSARY), None)
    term_nodes, term_edges = _term_mentions(kb, [d for d in with_id if d.id != glossary_id])
    return Graph(nodes=nodes | term_nodes, edges=edges + term_edges)


def _doc_node(kb: Kb, doc: Doc) -> Node:
    return Node(
        kind=doc.field("type", "doc"),
        title=doc.field("title"),
        summary=doc.field("summary"),
        status=doc.status,
        domain=doc.field("domain"),
        path=kb.rel(doc.path),
    )


def _link_edges(docs: list[Doc], nodes: dict[str, Node]) -> list[Edge]:
    """Typed relation edges, then [[id]] links that no related edge already covers."""
    edges: list[Edge] = []
    related: set[tuple[str, str]] = set()
    for doc in docs:
        relations = [(doc.id, r, dst) for r in RELATIONS for dst in doc.items(r) if dst in nodes]
        related.update((src, dst) for src, rel, dst in relations if rel == "related")
        edges += relations
        edges += [(doc.id, "links_to", dst) for dst in _wikilinks(doc, nodes, related)]
    return edges


def _wikilinks(doc: Doc, nodes: dict[str, Node], related: set[tuple[str, str]]) -> list[str]:
    """Return the known ids the body links to, minus itself and ids it already relates to."""
    targets = sorted(set(WIKILINK.findall(doc.prose)))
    return [t for t in targets if t in nodes and t != doc.id and (doc.id, t) not in related]


def _term_mentions(kb: Kb, docs: list[Doc]) -> tuple[dict[str, Node], list[Edge]]:
    """Return a node per glossary term that a doc mentions, with an edge from each such doc."""
    texts = [(d.id, _term_text(d)) for d in docs]
    nodes: dict[str, Node] = {}
    edges: list[Edge] = []
    for row in kb.glossary():
        if mentioned := _mentioning(row, texts):
            term_id = f"term:{row.term}"
            nodes[term_id] = _term_node(row)
            edges += [(i, "mentions", term_id) for i in mentioned]
    return nodes, edges


def _mentioning(row: GlossaryRow, texts: list[tuple[str, str]]) -> list[str]:
    """Return the ids whose (id, text) names the term or an alias as a whole word, any case."""
    names = [n for n in row.names if len(n) >= _MIN_TERM_CHARS]
    patterns = [word_pattern(n, re.IGNORECASE) for n in names]
    return [i for i, text in texts if any(p.search(text) for p in patterns)]


def _term_node(row: GlossaryRow) -> Node:
    return Node(
        kind="term", title=row.term, summary=row.meaning, status="", domain="", path=_GLOSSARY
    )


def _term_text(doc: Doc) -> str:
    return " ".join([doc.field("title"), " ".join(doc.items("aliases")), doc.body])


def save_graph(kb: Kb, graph: Graph) -> None:
    kb.index_dir.mkdir(exist_ok=True)
    text = json.dumps(graph, ensure_ascii=False, indent=1)
    (kb.index_dir / "graph.json").write_text(text, encoding="utf-8")


def load_graph(kb: Kb) -> Graph:
    """Return the graph from the last `keel index`, else build a fresh one."""
    try:
        loaded = _parse_graph(json.loads((kb.index_dir / "graph.json").read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        loaded = None
    # A missing or damaged cache is rebuilt from the docs.
    return loaded or build_graph(kb, kb.docs())


def _parse_graph(raw: dict[str, Any]) -> Graph | None:
    """Return the cached graph, or None when a node lacks a field. Other shape errors raise."""
    nodes: dict[str, Node] = raw["nodes"]
    if not all(set(Node.__annotations__) <= set(node) for node in nodes.values()):
        return None
    return Graph(nodes=nodes, edges=[(s, r, d) for s, r, d in raw["edges"]])


def find_node(kb: Kb, graph: Graph, ref: str) -> str:
    """Return the node id for a doc id, a term, or a glossary alias."""
    if ref in graph["nodes"]:
        return ref
    term = f"term:{ref}".lower()
    found = next((n for n in graph["nodes"] if n.lower() == term), None)
    return found or _alias_node(kb, graph, ref)


def _alias_node(kb: Kb, graph: Graph, ref: str) -> str:
    """Return the term node for a glossary alias, or say why ref has no node."""
    wanted = ref.lower()
    row = next((r for r in kb.glossary() if wanted in (n.lower() for n in r.names)), None)
    if row is None:
        msg = f"'{ref}' is not a doc id or glossary term in the graph. Use `keel search` first."
        raise KeelError(msg)
    term_id = f"term:{row.term}"
    if term_id not in graph["nodes"]:
        msg = f"'{ref}' is in the glossary ({row.term}) but no doc mentions it yet."
        raise KeelError(msg)
    return term_id


def describe(graph: Graph, node_id: str) -> str:
    node = graph["nodes"].get(node_id)
    if node is None:
        return f"{node_id} : "
    flag = "" if node["status"] in {"active", ""} else f" [{node['status'].upper()}]"
    return f"{node_id}{flag} : {node['summary'] or node['title']}"


def neighbors(graph: Graph, start: str, depth: int, relation: str | None, limit: int) -> list[str]:
    """Lines for a breadth-first walk, at most `limit` new nodes per node and per level."""
    lines = [describe(graph, start)]
    seen, frontier = {start}, [start]
    for level in range(1, depth + 1):
        indent, found = "  " * level, []
        for current in frontier:
            prefix = current if level > 1 else ""
            shown, new, cut = _branch(_touching(graph, current, relation), seen, limit)
            lines += [f"{indent}{prefix} {arrow} {describe(graph, o)}" for o, arrow in shown]
            if cut:
                lines.append(f"{indent}  ... more, narrow with --rel")
            seen.update(new)
            found += new
        frontier = found[:limit]
    if len(seen) == 1:
        lines.append("  (no connections)")
    return lines


def _branch(
    edges: Iterable[tuple[str, str]], seen: set[str], limit: int
) -> tuple[list[tuple[str, str]], list[str], bool]:
    """Pick the edges to show from one node: (shown edges, new nodes, whether limit cut some)."""
    shown: list[tuple[str, str]] = []
    new: list[str] = []
    for other, arrow in edges:
        # Show every edge to a node found from here, but never walk back to an earlier one.
        if other in seen and other not in new:
            continue
        if other not in new:
            if len(new) >= limit:
                return shown, new, True
            new.append(other)
        shown.append((other, arrow))
    return shown, new, False


def _touching(graph: Graph, node: str, relation: str | None) -> Iterator[tuple[str, str]]:
    """Yield (other node, arrow) for each edge of node, in edge order."""
    for src, rel, dst in graph["edges"]:
        if relation and rel != relation:
            continue
        if src == node:
            yield dst, f"--{rel}-->"
        elif dst == node:
            yield src, f"<--{rel}--"


def _walk(edges: Iterable[Edge], start: str, goal: str) -> dict[str, tuple[str, str] | None]:
    """Breadth-first predecessors from start, edges followed in both directions."""
    adjacent: dict[str, list[tuple[str, str]]] = {}
    for src, rel, dst in edges:
        adjacent.setdefault(src, []).append((dst, f"--{rel}-->"))
        adjacent.setdefault(dst, []).append((src, f"<--{rel}--"))
    previous: dict[str, tuple[str, str] | None] = {start: None}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        if current == goal:
            break
        for nxt, label in adjacent.get(current, []):
            if nxt not in previous:
                previous[nxt] = (current, label)
                queue.append(nxt)
    return previous


def shortest_path(graph: Graph, start: str, goal: str) -> list[str] | None:
    """Lines for the shortest path; term mentions are used only when explicit links have none."""
    previous = _walk((e for e in graph["edges"] if e[1] != "mentions"), start, goal)
    if goal not in previous:
        previous = _walk(graph["edges"], start, goal)
    if goal not in previous:
        return None
    steps, current = [], goal
    while (step := previous[current]) is not None:
        parent, label = step
        steps.append(f"  {label} {describe(graph, current)}")
        current = parent
    return [describe(graph, start), *reversed(steps)]


def orphans(graph: Graph) -> list[str]:
    linked = {node for src, _, dst in graph["edges"] for node in (src, dst)}
    return [
        describe(graph, n)
        for n, node in sorted(graph["nodes"].items())
        if node["kind"] != "term" and n not in linked and node["path"] != _GLOSSARY
    ]


def to_mermaid(graph: Graph) -> list[str]:
    # Numbered, because a Mermaid id cannot hold every character of a doc id or term.
    names = {node_id: f"n{i}" for i, node_id in enumerate(graph["nodes"])}
    lines = ["graph LR"]
    for node_id, node in graph["nodes"].items():
        label = (node["title"] or node_id).replace('"', "'")
        shape = f'(("{label}"))' if node["kind"] == "term" else f'["{label}"]'
        lines.append(f"  {names[node_id]}{shape}")
    lines += [f"  {names[s]} -->|{r}| {names[d]}" for s, r, d in graph["edges"]]
    return lines


def to_dot(graph: Graph) -> list[str]:
    def quoted(node_id: str) -> str:
        return '"' + node_id.replace('"', '\\"') + '"'

    lines = ["digraph kb {", "  rankdir=LR;"]
    for node_id, node in graph["nodes"].items():
        label = (node["title"] or node_id).replace('"', "'")
        shape = "ellipse" if node["kind"] == "term" else "box"
        lines.append(f'  {quoted(node_id)} [label="{label}", shape={shape}];')
    lines += [f'  {quoted(s)} -> {quoted(d)} [label="{r}"];' for s, r, d in graph["edges"]]
    lines.append("}")
    return lines
