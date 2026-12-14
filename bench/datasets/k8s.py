"""Real-question dataset: Kubernetes docs (CC BY 4.0) and Stack Overflow questions (CC BY-SA)."""

import gzip
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parents[2]
WORK = REPO / "bench" / ".work" / "k8s"
SITE = WORK / "website"
DOCS = SITE / "content" / "en" / "docs"
CORPUS = WORK / "corpus"
CACHE = WORK / "cache"
API = "https://api.stackexchange.com/2.3/"
TARGET = 500  # stop collecting once this many questions keep
MAX_PAGES = 25  # anonymous calls cannot go above page 25
MIN_QUOTA = 30  # stop when the API says fewer requests remain
PAGE_SIZE = 100
DEV_EVERY = 5
SUMMARY_CHARS = 200
REDIRECT_HOPS = 5
REDIRECT_FIELDS = 3
LINK = re.compile(r"https?://(?:[\w-]+\.)*(?:kubernetes|k8s)\.io(/[^\s\"'<>)\]]*)", re.IGNORECASE)

Meta = dict[str, Any]
Redirects = tuple[dict[str, str], list[tuple[str, str]]]


class QuotaError(Exception):
    """The Stack Exchange API refused or is close to its daily quota."""


def _git(*args: str, capture: bool = False) -> str:
    git = shutil.which("git")
    if git is None:
        sys.exit("git not found")
    out = subprocess.run([git, *args], check=True, capture_output=capture, text=True)
    return out.stdout if capture else ""


def clone() -> None:
    """Sparse-clone the English docs and fetch the redirect table, once."""
    if not SITE.exists():
        WORK.mkdir(parents=True, exist_ok=True)
        url = "https://github.com/kubernetes/website"
        _git("clone", "-q", "--depth", "1", "--filter=blob:none", "--sparse", url, str(SITE))
        _git("-C", str(SITE), "sparse-checkout", "set", "content/en/docs")
    redirects = WORK / "redirects.txt"
    if not redirects.exists():  # one blob, fetched lazily by the blob filter
        redirects.write_text(
            _git("-C", str(SITE), "show", "HEAD:static/_redirects.base", capture=True)
        )


def split_front(text: str) -> tuple[Meta, str]:
    match = re.match(r"---\s*\n(.*?)\n---\s*\n?(.*)", text, re.DOTALL)
    if not match:
        return {}, text
    try:
        meta = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        return {}, match.group(2)
    return meta, match.group(2)


def _tooltip_text(match: re.Match[str]) -> str:
    """Keep the visible text of a glossary_tooltip shortcode, else its term id."""
    attrs = match.group(1)
    found = re.search(r'text="([^"]*)"', attrs) or re.search(r'term_id="([^"]*)"', attrs)
    return found.group(1) if found else ""


def strip_shortcodes(body: str) -> str:
    body = re.sub(
        r"\{\{[<%]\s*glossary_tooltip\b(.*?)[>%]\}\}", _tooltip_text, body, flags=re.DOTALL
    )
    body = re.sub(r"\{\{[<%].*?[>%]\}\}", "", body, flags=re.DOTALL)
    body = re.sub(r"<!--.*?-->", "", body, flags=re.DOTALL)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def first_sentence(body: str) -> str:
    fence = False
    for line in body.splitlines():
        text = line.strip()
        if text.startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence or not text or text.startswith(("#", "|", "<", "!", "-", "*", ">")):
            continue
        text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
        return re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]
    return ""


def one_line(value: object, limit: int | None = None) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip().replace('"', "'")
    return f'"{text[:limit].rstrip() if limit else text}"'


def page_url(rel: Path, meta: Meta) -> str:
    """Return the Hugo URL: /docs/<path>/, where _index.md and index.md map to their folder."""
    if meta.get("url"):
        return "/" + str(meta["url"]).strip("/").lower() + "/"
    parts = list(rel.with_suffix("").parts)
    if parts[-1] in {"_index", "index"}:
        parts.pop()
    elif meta.get("slug"):
        parts[-1] = str(meta["slug"])
    return "/" + "/".join(["docs", *parts]).lower() + "/"


def _unique_id(url: str, seen: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", url.lower()[len("/docs/") :]).strip("-") or "docs-home"
    doc_id, n = base, 2
    while doc_id in seen:
        doc_id, n = f"{base}-{n}", n + 1
    seen.add(doc_id)
    return doc_id


def _is_page(path: Path, bundles: set[Path], meta: Meta, body: str) -> bool:
    """Tell pages from leaf-bundle resources and from headless or unrendered files."""
    if path.name != "index.md" and any(b in path.parents for b in bundles):
        return False
    build = meta.get("_build") or {}
    return bool(body) and not meta.get("headless") and build.get("render") not in {False, "never"}


def build_corpus() -> tuple[dict[str, str], int, int]:
    """Write one keel doc per docs page; return (url to id, page count, skipped files)."""
    bundles = {p.parent for p in DOCS.rglob("index.md")}
    url_to_id: dict[str, str] = {}
    seen: set[str] = set()
    skipped = 0
    for path in sorted(DOCS.rglob("*.md")):
        rel = path.relative_to(DOCS)
        meta, body = split_front(path.read_text(errors="replace"))
        body = strip_shortcodes(body)
        if not _is_page(path, bundles, meta, body):
            skipped += 1
            continue
        url = page_url(rel, meta)
        doc_id = _unique_id(url, seen)
        url_to_id[url] = doc_id
        for alias in meta.get("aliases") or []:
            target = (
                str(alias)
                if str(alias).startswith("/")
                else url.rsplit("/", 2)[0] + "/" + str(alias)
            )
            url_to_id.setdefault("/" + target.strip("/").lower() + "/", doc_id)
        title = meta.get("title") or path.stem
        summary = meta.get("description") or first_sentence(body) or title
        meta_lines = (
            f"id: {doc_id}\ntitle: {one_line(title)}\nsummary: {one_line(summary, SUMMARY_CHARS)}"
        )
        dest = CORPUS / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(f"---\n{meta_lines}\ntype: reference\nstatus: active\n---\n\n{body}\n")
    (WORK / "url_to_id.json").write_text(json.dumps(url_to_id, indent=1, sort_keys=True))
    return url_to_id, len(seen), skipped


def parse_redirects(text: str) -> Redirects:
    """Return exact and prefix /docs redirects from a Netlify _redirects file."""
    exact: dict[str, str] = {}
    prefix: list[tuple[str, str]] = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < REDIRECT_FIELDS or not fields[0].startswith("/docs"):
            continue
        status = fields[2]
        if not status.rstrip("!").isdigit() or not status.startswith("30"):
            continue
        src, dst = fields[0].lower(), fields[1].split("#")[0].lower()
        if not src.endswith("*"):
            exact["/" + src.strip("/") + "/"] = "/" + dst.strip("/") + "/"
        elif ":splat" not in dst:
            prefix.append((src[:-1], dst))
    return exact, prefix


def docs_path(link_path: str) -> str | None:
    """Return the normalized /docs/.../ path of an English docs link, or None for other pages."""
    path = link_path.split("#", maxsplit=1)[0].split("?", maxsplit=1)[0]
    path = urllib.parse.unquote(path).lower()
    path = re.sub(r"(index\.html?|\.md|\.html?)$", "", path)
    parts = [x for x in path.split("/") if x]
    if parts[:1] == ["en"]:
        parts = parts[1:]
    if parts[:1] != ["docs"]:
        return None
    return "/" + "/".join(parts) + "/"


def map_path(path: str, url_to_id: dict[str, str], redirects: Redirects) -> str | None:
    """Follow redirects until a docs path reaches a corpus page, at most REDIRECT_HOPS times."""
    exact, prefix = redirects
    for _ in range(REDIRECT_HOPS):
        if path in url_to_id:
            return url_to_id[path]
        nxt = exact.get(path) or next((d for s, d in prefix if path.startswith(s)), None)
        if not nxt or nxt == path:
            return None
        path = nxt
    return None


@dataclass
class StackExchange:
    """Cached, quota-aware client for the anonymous Stack Exchange API."""

    requests: int = 0
    quota_remaining: int | None = None

    def get(self, endpoint: str, **params: str | int) -> dict[str, Any]:
        params.setdefault("site", "stackoverflow")
        url = API + endpoint + "?" + urllib.parse.urlencode(sorted(params.items()))
        key = hashlib.sha1(url.encode(), usedforsecurity=False).hexdigest()[:16]
        cached = CACHE / f"{key}.json"
        if cached.exists():
            data: dict[str, Any] = json.loads(cached.read_text())
            return data
        if self.quota_remaining is not None and self.quota_remaining < MIN_QUOTA:
            msg = "quota low"
            raise QuotaError(msg)
        data = json.loads(self._fetch(url))
        self.requests += 1
        self.quota_remaining = data.get("quota_remaining")
        if "error_id" in data:
            msg = f"API error: {data}"
            raise QuotaError(msg)
        CACHE.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps({"url": url, **data}))
        time.sleep(data.get("backoff", 0) + 0.3)
        return data

    @staticmethod
    def _fetch(url: str) -> bytes:
        headers = {"Accept-Encoding": "gzip", "User-Agent": "keel-kb-bench"}
        request = urllib.request.Request(url, headers=headers)  # noqa: S310
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
                raw: bytes = response.read()
        except urllib.error.HTTPError as e:  # API errors come back as 400 with a JSON body
            raw = e.read()
        return gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw


@dataclass
class Collected:
    questions: list[dict[str, Any]] = field(default_factory=list)
    scanned: int = 0
    unmapped: int = 0


def _gold(answer: str, url_to_id: dict[str, str], redirects: Redirects) -> tuple[list[str], bool]:
    """Return the corpus ids an answer links to, and whether it links any English docs page."""
    gold: list[str] = []
    links_docs = False
    for link_path in LINK.findall(answer):
        path = docs_path(link_path)
        links_docs = links_docs or path is not None
        doc_id = map_path(path, url_to_id, redirects) if path else None
        if doc_id and doc_id not in gold:
            gold.append(doc_id)
    return gold, links_docs


def collect(api: StackExchange, url_to_id: dict[str, str], redirects: Redirects) -> Collected:
    """Page through top-voted questions; keep those whose accepted answer links a docs page."""
    found, seen = Collected(), set()
    for page in range(1, MAX_PAGES + 1):
        try:
            qs = api.get(
                "questions",
                tagged="kubernetes",
                sort="votes",
                order="desc",
                pagesize=PAGE_SIZE,
                page=page,
            )
            if not qs["items"]:  # has_more is unreliable for anonymous calls, so page until empty
                break
            items = [q for q in qs["items"] if q.get("accepted_answer_id")]
            ids = ";".join(str(q["accepted_answer_id"]) for q in items)
            answers = api.get(f"answers/{ids}", filter="withbody", pagesize=PAGE_SIZE)
        except QuotaError as e:
            print("stopping:", e, file=sys.stderr)
            break
        bodies = {a["answer_id"]: a["body"] for a in answers["items"]}
        for q in (
            q for q in items if q["question_id"] not in seen
        ):  # vote order shifts between pages
            seen.add(q["question_id"])
            found.scanned += 1
            gold, links_docs = _gold(bodies.get(q["accepted_answer_id"], ""), url_to_id, redirects)
            if gold:
                split = "dev" if q["question_id"] % DEV_EVERY == 0 else "test"
                question = {"type": "real", "q": html.unescape(q["title"]), "gold": gold}
                found.questions.append({**question, "split": split, "so_id": q["question_id"]})
            elif links_docs:
                found.unmapped += 1
        if len(found.questions) >= TARGET:
            break
    return found


def main() -> None:
    clone()
    url_to_id, n_docs, skipped = build_corpus()
    redirects = parse_redirects((WORK / "redirects.txt").read_text())
    api = StackExchange()
    found = collect(api, url_to_id, redirects)
    qs = found.questions
    (WORK / "questions.jsonl").write_text("".join(json.dumps(q) + "\n" for q in qs))
    dev = sum(q["split"] == "dev" for q in qs)
    linked = len(qs) + found.unmapped
    summary = {
        "corpus_docs": n_docs,
        "skipped_files": skipped,
        "questions": len(qs),
        "dev": dev,
        "test": len(qs) - dev,
        "gold_per_q": round(sum(len(q["gold"]) for q in qs) / max(len(qs), 1), 2),
        "accepted_answers_scanned": found.scanned,
        "questions_with_en_docs_link": linked,
        "share_mapped": round(len(qs) / max(linked, 1), 3),
        "api_requests_this_run": api.requests,
        "api_responses_cached": len(list(CACHE.glob("*.json"))),
        "quota_remaining": api.quota_remaining,
    }
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
