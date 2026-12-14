"""Real-question retrieval dataset: Kubernetes English docs + Stack Overflow titles.

Run: bench/.work/venv/bin/python bench/datasets/k8s.py
Writes under bench/.work/k8s/: website/ (sparse clone), corpus/, url_to_id.json,
cache/ (raw Stack Exchange API responses, reused on re-run), questions.jsonl.

Corpus: kubernetes/website content/en/docs, CC BY 4.0.
Questions: Stack Overflow titles, CC BY-SA. Gold = docs pages linked from the accepted answer.
"""
import gzip
import hashlib
import html
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
WORK = REPO / "bench" / ".work" / "k8s"
SITE = WORK / "website"
DOCS = SITE / "content" / "en" / "docs"
CORPUS = WORK / "corpus"
CACHE = WORK / "cache"
API = "https://api.stackexchange.com/2.3/"
TARGET = 500          # stop collecting once this many questions keep
MAX_PAGES = 25        # anonymous calls cannot go above page 25
MIN_QUOTA = 30        # stop when the API says fewer requests remain
stats = {"requests": 0, "quota_remaining": None}


# ------------------------------------------------------------------ corpus
def clone():
    if not SITE.exists():
        WORK.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--sparse",
                        "https://github.com/kubernetes/website", str(SITE)], check=True)
        subprocess.run(["git", "-C", str(SITE), "sparse-checkout", "set", "content/en/docs"], check=True)
    redirects = WORK / "redirects.txt"
    if not redirects.exists():  # one blob, fetched lazily by the blob filter
        redirects.write_text(subprocess.run(["git", "-C", str(SITE), "show", "HEAD:static/_redirects.base"],
                                            check=True, capture_output=True, text=True).stdout)
    return redirects.read_text()


def split_front(text):
    m = re.match(r"---\s*\n(.*?)\n---\s*\n?(.*)", text, re.S)
    if not m:
        return {}, text
    try:
        return yaml.safe_load(m.group(1)) or {}, m.group(2)
    except yaml.YAMLError:
        return {}, m.group(2)


def strip_shortcodes(body):
    body = re.sub(r"\{\{[<%]\s*glossary_tooltip\b(.*?)[>%]\}\}",
                  lambda m: (re.search(r'text="([^"]*)"', m.group(1)) or re.search(r'term_id="([^"]*)"', m.group(1)) or [None, ""])[1],
                  body, flags=re.S)
    body = re.sub(r"\{\{[<%].*?[>%]\}\}", "", body, flags=re.S)
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def first_sentence(body):
    fence = False
    for line in body.splitlines():
        s = line.strip()
        if s.startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence or not s or s.startswith(("#", "|", "<", "!", "-", "*", ">")):
            continue
        s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
        return re.split(r"(?<=[.!?])\s", s, 1)[0]
    return ""


def one_line(s, n=None):
    s = re.sub(r"\s+", " ", str(s or "")).strip().replace('"', "'")
    return '"{}"'.format(s[:n].rstrip() if n else s)


def page_url(rel, meta):
    """Hugo URL: /docs/<path>/, _index.md and index.md map to the folder, lowercased (Hugo default)."""
    if meta.get("url"):
        return "/" + str(meta["url"]).strip("/").lower() + "/"
    parts = list(rel.with_suffix("").parts)
    if parts[-1] in ("_index", "index"):
        parts.pop()
    elif meta.get("slug"):
        parts[-1] = str(meta["slug"])
    return "/" + "/".join(["docs"] + parts).lower() + "/"


def build_corpus():
    bundles = {p.parent for p in DOCS.rglob("index.md")}
    url_to_id, seen, skipped = {}, set(), 0
    for p in sorted(DOCS.rglob("*.md")):
        rel = p.relative_to(DOCS)
        # Files inside a leaf bundle (dir with index.md) are page resources, not pages.
        if p.name != "index.md" and any(b in p.parents for b in bundles):
            skipped += 1
            continue
        meta, body = split_front(p.read_text(errors="replace"))
        build = meta.get("_build") or {}
        body = strip_shortcodes(body)
        if meta.get("headless") or build.get("render") in (False, "never") or not body:
            skipped += 1
            continue
        url = page_url(rel, meta)
        did = re.sub(r"[^a-z0-9]+", "-", url.lower()[len("/docs/"):]).strip("-") or "docs-home"
        base, n = did, 2
        while did in seen:
            did, n = "{}-{}".format(base, n), n + 1
        seen.add(did)
        url_to_id[url] = did
        for alias in meta.get("aliases") or []:
            a = str(alias)
            a = a if a.startswith("/") else url.rsplit("/", 2)[0] + "/" + a
            url_to_id.setdefault("/" + a.strip("/").lower() + "/", did)
        title = meta.get("title") or p.stem
        summary = meta.get("description") or first_sentence(body) or title
        dest = CORPUS / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("---\nid: {}\ntitle: {}\nsummary: {}\ntype: reference\nstatus: active\n---\n\n{}\n".format(
            did, one_line(title), one_line(summary, 200), body))
    (WORK / "url_to_id.json").write_text(json.dumps(url_to_id, indent=1, sort_keys=True))
    return url_to_id, len(seen), skipped


# ------------------------------------------------------------------ links
def parse_redirects(text):
    exact, prefix = {}, []
    for line in text.splitlines():
        f = line.split()
        if len(f) < 3 or not f[0].startswith("/docs") or not f[2].rstrip("!").isdigit() or not f[2].startswith("30"):
            continue
        src, dst = f[0].lower(), f[1].split("#")[0].lower()
        if src.endswith("*"):
            if ":splat" not in dst:
                prefix.append((src[:-1], dst))
        else:
            exact["/" + src.strip("/") + "/"] = "/" + dst.strip("/") + "/"
    return exact, prefix


LINK = re.compile(r"https?://(?:[\w-]+\.)*(?:kubernetes|k8s)\.io(/[^\s\"'<>)\]]*)", re.I)


def map_link(path, url_to_id, redirects):
    path = urllib.parse.unquote(path.split("#")[0].split("?")[0]).lower()
    path = re.sub(r"(index\.html?|\.md|\.html?)$", "", path)
    parts = [x for x in path.split("/") if x]
    if not parts:
        return False
    if parts[0] == "en":
        parts = parts[1:]
    if not parts or parts[0] != "docs":  # other language, blog, or non-docs
        return False
    path = "/" + "/".join(parts) + "/"
    exact, prefix = redirects
    for _ in range(5):
        if path in url_to_id:
            return url_to_id[path]
        nxt = exact.get(path) or next((d for s, d in prefix if path.startswith(s)), None)
        if not nxt or nxt == path:
            return None
        path = nxt
    return None


# ------------------------------------------------------------------ API
def api(endpoint, **params):
    params.setdefault("site", "stackoverflow")
    url = API + endpoint + "?" + urllib.parse.urlencode(sorted(params.items()))
    f = CACHE / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".json")
    if f.exists():
        return json.loads(f.read_text())
    if stats["quota_remaining"] is not None and stats["quota_remaining"] < MIN_QUOTA:
        raise RuntimeError("quota low")
    req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": "keel-kb-bench"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:  # API errors come back as 400 with a JSON body
        raw = e.read()
    data = json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
    stats["requests"] += 1
    stats["quota_remaining"] = data.get("quota_remaining")
    if "error_id" in data:
        raise RuntimeError("API error: {}".format(data))
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"url": url, **data}))
    time.sleep(data.get("backoff", 0) + 0.3)
    return data


def collect(url_to_id, redirects):
    out, scanned, seen = [], 0, set()
    for page in range(1, MAX_PAGES + 1):
        try:
            qs = api("questions", tagged="kubernetes", sort="votes", order="desc", pagesize=100, page=page)
            if not qs["items"]:  # has_more is unreliable for anonymous calls, so page until empty
                break
            items = [q for q in qs["items"] if q.get("accepted_answer_id")]
            ans = api("answers/" + ";".join(str(q["accepted_answer_id"]) for q in items),
                      filter="withbody", pagesize=100)
        except RuntimeError as e:
            print("stopping:", e, file=sys.stderr)
            break
        bodies = {a["answer_id"]: a["body"] for a in ans["items"]}
        for q in items:
            if q["question_id"] in seen:  # vote order shifts between pages
                continue
            seen.add(q["question_id"])
            scanned += 1
            body = bodies.get(q["accepted_answer_id"], "")
            gold, en_docs = [], False
            for path in LINK.findall(body):
                did = map_link(path, url_to_id, redirects)
                en_docs = en_docs or did is not False
                if did and did not in gold:
                    gold.append(did)
            if gold:
                out.append({"type": "real", "q": html.unescape(q["title"]), "gold": gold,
                            "split": "dev" if q["question_id"] % 5 == 0 else "test", "so_id": q["question_id"]})
            elif en_docs:
                stats["unmapped_link_questions"] = stats.get("unmapped_link_questions", 0) + 1
        if len(out) >= TARGET:
            break
    stats["scanned"] = scanned
    return out


def main():
    clone()
    url_to_id, n_docs, skipped = build_corpus()
    redirects = parse_redirects((WORK / "redirects.txt").read_text())
    qs = collect(url_to_id, redirects)
    (WORK / "questions.jsonl").write_text("".join(json.dumps(q) + "\n" for q in qs))
    dev = sum(q["split"] == "dev" for q in qs)
    linked = len(qs) + stats.get("unmapped_link_questions", 0)
    print(json.dumps({
        "corpus_docs": n_docs, "skipped_files": skipped, "questions": len(qs), "dev": dev, "test": len(qs) - dev,
        "gold_per_q": round(sum(len(q["gold"]) for q in qs) / max(len(qs), 1), 2),
        "accepted_answers_scanned": stats.get("scanned"),
        "questions_with_en_docs_link": linked, "share_mapped": round(len(qs) / max(linked, 1), 3),
        "api_requests_this_run": stats["requests"], "api_responses_cached": len(list(CACHE.glob("*.json"))), "quota_remaining": stats["quota_remaining"],
    }, indent=1))


if __name__ == "__main__":
    main()
