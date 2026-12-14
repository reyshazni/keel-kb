#!/usr/bin/env python3
"""keel: the single read/write front door to a keel-kb knowledge base.

Stdlib only (Python 3.11+). Optional extras:
  - ripgrep (rg)             faster search prefilter
  - duckdb (pip)             `keel sql`, `keel schema`, Excel ingest
  - markitdown / docling     PDF / DOCX / PPTX conversion on ingest

Configuration lives in keel.yaml at the toolkit root and is read once, in load_config().
Every read command is designed to map 1:1 to a future MCP tool
(search, get, glossary, source, schema, sql), so content never moves
when the interface changes.
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

__version__ = "0.1.0"
TOOL = Path(__file__).resolve().parent.parent
TEMPLATES = TOOL / "templates"
PII_DIR = TOOL / "pii"

TYPES = {"note", "metric", "sop", "policy", "guide", "faq", "reference", "decision", "source", "data-dictionary"}
STATUSES = {"draft", "active", "deprecated", "superseded", "archived"}
CLASSES = {"public", "internal", "confidential"}  # "restricted" never lives in this repo
# mode: local keeps only the fields a note needs to be found and trusted; mode: git adds team governance.
REQUIRED_LOCAL = ["id", "title", "summary", "type", "status"]
REQUIRED = ["id", "title", "summary", "type", "domain", "owner", "status",
            "classification", "sources", "last_reviewed", "review_by"]
SKIP_NAMES = {"INDEX.md", "index.md", "README.md"}
# Typed relations (frontmatter lists of doc ids). Edges point from this doc to the listed ids.
RELATIONS = {
    "related": "related to",
    "depends_on": "requires (do/know this first)",
    "part_of": "is a step/part of",
    "next": "is followed by",
    "uses": "uses source/table",
    "supersedes": "replaces",
    "superseded_by": "replaced by",
}
# Question words dropped from queries, per language in keel.yaml `languages`.
# To add a language, add a line here (see https://reyshazni.github.io/keel-kb/guides/customize/).
STOPWORDS_BY_LANG = {
    "en": "a an the of to in on for and or is are be with how what when who which do does can i we our "
          "my at by from as it this that",
    "es": "el la los las un una de del al y o en con por para que qué como cómo cuando cuándo quien "
          "quién es son se lo su sus mi",
    "id": "yang dan di ke dari untuk dengan atau ini itu apa bagaimana kapan siapa adalah ada pada "
          "tidak kalau jika gimana gak ga nya",
}
# Chinese and Japanese have no spaces between words. Runs of these characters are split into
# overlapping 2-character pieces (bigrams), the usual approach of CJK search analyzers.
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")
HIRAGANA = re.compile(r"^[\u3040-\u309f]+$")
CJK_STOP = set("的是在了吗呢么什哪里个这那有和与也就都")


def cjk_bigrams(run):
    grams = [run] if len(run) < 2 else [run[i:i + 2] for i in range(len(run) - 1)]
    # drop pieces made only of hiragana (Japanese particles and endings) or Chinese function characters
    return [g for g in grams if not HIRAGANA.match(g) and not set(g) <= CJK_STOP]


def tokenize(text):
    out = []
    for t in re.findall(r"[\w/.-]+", text.lower()):
        if not CJK.search(t):
            out.append(t)
            continue
        for part in re.split(r"([\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+)", t):
            if CJK.fullmatch(part or " "):
                out += cjk_bigrams(part)
            elif part:
                out.append(part)
    return out


def term_pattern(t):
    """CJK pieces match anywhere; other terms must start at a word boundary."""
    return re.compile(re.escape(t) if CJK.search(t) else r"(?<!\w)" + re.escape(t))


# ----------------------------------------------------------------- helpers
def today():
    return dt.date.today()


def slugify(text):
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return text[:60] or "untitled"


def rel(path):
    try:
        return str(Path(path).resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def die(msg, code=1):
    print("error: " + msg, file=sys.stderr)
    sys.exit(code)


def _scalar(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def parse_frontmatter(text):
    """Minimal YAML-subset parser: `key: value`, `key: [a, b]`, and `key:` + `- item` lists."""
    if not text.startswith("---"):
        return {}, text, 0
    lines = text.split("\n")
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return {}, text, 0
    meta, key = {}, None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                inner = val[1:-1].strip()
                meta[key] = [_scalar(x) for x in inner.split(",")] if inner else []
            elif val == "":
                meta[key] = []
            else:
                meta[key] = _scalar(val)
        elif key and re.match(r"^\s*-\s+", line):
            if not isinstance(meta.get(key), list):
                meta[key] = []
            meta[key].append(_scalar(re.sub(r"^\s*-\s+", "", line)))
    body = "\n".join(lines[end + 1:])
    return meta, body, end + 1


def as_list(v):
    if v is None or v == "":
        return []
    return v if isinstance(v, list) else [v]


# ------------------------------------------------------------------ config
def load_config():
    """keel.yaml uses the same YAML subset as doc frontmatter."""
    f = TOOL / "keel.yaml"
    cfg = parse_frontmatter("---\n" + f.read_text(encoding="utf-8") + "\n---")[0] if f.exists() else {}
    cfg.setdefault("name", "Knowledge base")
    cfg.setdefault("kb_root", ".")
    cfg.setdefault("mode", "git")
    cfg["languages"] = as_list(cfg.get("languages")) or ["en"]
    cfg["domains"] = as_list(cfg.get("domains"))
    cfg["pii_packs"] = as_list(cfg.get("pii_packs")) or ["default"]
    cfg["review_months"] = int(cfg.get("review_months") or 6)
    return cfg


def load_pii(packs):
    """Each pack is pii/<name>.json: {"errors": [[label, regex], ...], "warnings": [...]}.
    An optional third item "luhn" keeps only matches whose digits pass the Luhn checksum (card numbers)."""
    errors, warnings = [], []
    for name in packs:
        f = PII_DIR / (name + ".json")
        if not f.exists():
            die("keel.yaml pii_packs: no pack '{}' (have: {})".format(
                name, ", ".join(sorted(p.stem for p in PII_DIR.glob("*.json")))))
        pack = json.loads(f.read_text(encoding="utf-8"))
        errors += [(e[0], re.compile(e[1]), e[2] if len(e) > 2 else None) for e in pack.get("errors", [])]
        warnings += [(e[0], re.compile(e[1]), e[2] if len(e) > 2 else None) for e in pack.get("warnings", [])]
    return errors, warnings


CFG = load_config()
if CFG["mode"] not in ("git", "local"):
    die("keel.yaml mode must be git or local, got '{}'".format(CFG["mode"]))
ROOT = (TOOL / CFG["kb_root"]).resolve()
KB = ROOT / "kb"
RAW = ROOT / "raw"
DATA = ROOT / "data"
INDEX_DIR = ROOT / ".index"
INBOX = ROOT / "inbox"
EVALS = ROOT / "evals" / "golden.jsonl"
MANIFEST = RAW / "MANIFEST.csv"
DB_PATH = DATA / "kb.duckdb"
STOPWORDS = {w for lang in CFG["languages"] for w in STOPWORDS_BY_LANG.get(lang, "").split()}
PII_ERRORS, PII_WARNINGS = load_pii(CFG["pii_packs"])


def review_by_date(start=None):
    """start + review_months, clamped to day 28 so every month is valid."""
    d = start or today()
    m = d.month - 1 + CFG["review_months"]
    return dt.date(d.year + m // 12, m % 12 + 1, min(d.day, 28))


def iter_docs(include_archive=False):
    if not KB.exists():
        return
    for p in sorted(KB.rglob("*.md")):
        if p.name in SKIP_NAMES:
            continue
        if not include_archive and "archive" in p.relative_to(KB).parts:
            continue
        yield p


def load_doc(path):
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    meta, body, offset = parse_frontmatter(text)
    return {"path": Path(path), "meta": meta, "body": body, "text": text, "offset": offset}


def all_docs(include_archive=False):
    return [load_doc(p) for p in iter_docs(include_archive)]


def id_map(docs=None):
    docs = docs if docs is not None else all_docs(include_archive=True)
    return {d["meta"].get("id"): d for d in docs if d["meta"].get("id")}


# ---------------------------------------------------------------- glossary
def load_glossary():
    """Rows of kb/glossary.md table: | Term | Aliases (comma separated) | Meaning |"""
    g = KB / "glossary.md"
    rows = []
    if not g.exists():
        return rows
    for line in g.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or re.match(r"^\|\s*-", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or cells[0].lower() == "term":
            continue
        aliases = [a.strip() for a in cells[1].split(",") if a.strip()]
        rows.append({"term": cells[0], "aliases": aliases, "meaning": cells[2]})
    return rows


def expand_terms(query):
    q = query.lower()
    tokens = [t for t in tokenize(q) if (len(t) > 1 or CJK.search(t)) and t not in STOPWORDS]
    groups = [[t] for t in tokens]
    for row in load_glossary():
        names = [row["term"]] + row["aliases"]
        lowered = [n.lower() for n in names]
        if any((n in q) if CJK.search(n) else re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", q)
               for n in lowered if n):
            groups.append(lowered)
    return groups


# ------------------------------------------------------------------ search
def _rg_candidates(terms):
    rg = shutil.which("rg")
    if not rg or not KB.exists():
        return None
    cmd = [rg, "-l", "-i", "-F", "--glob", "*.md", "--glob", "!archive/**"]
    for t in terms:
        cmd += ["-e", t]
    cmd.append(str(KB))
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except Exception:
        return None
    if out.returncode not in (0, 1):
        return None
    return [Path(p) for p in out.stdout.splitlines() if Path(p).name not in SKIP_NAMES]


# ponytail: one fixed cutoff tuned on the demo KB (bench/questions.jsonl). Make it per-KB if real KBs disagree.
WEAK_SCORE = 6


def show(path):
    """Path as the user sees it: relative to the repo root, so it opens from where bin/keel runs."""
    try:
        return str(Path(path).resolve().relative_to(TOOL))
    except ValueError:
        return str(path)


def search(query, n=5, domain=None, include_inactive=False):
    groups = expand_terms(query)
    if not groups:
        return []
    terms = sorted({t for g in groups for t in g})
    cands = _rg_candidates(terms)
    paths = cands if cands is not None else list(iter_docs())
    results = []
    glossary = (KB / "glossary.md").resolve()
    for p in paths:
        if Path(p).resolve() == glossary:
            continue  # the glossary expands the query; `bin/keel glossary` shows it
        d = load_doc(p)
        m = d["meta"]
        if domain and m.get("domain") != domain:
            continue
        status = m.get("status", "")
        if not include_inactive and status in ("archived",):
            continue
        title = str(m.get("title", "")).lower()
        summary = str(m.get("summary", "")).lower()
        aliases = " ".join(as_list(m.get("aliases"))).lower()
        did = str(m.get("id", "")).lower()
        body = d["body"].lower()
        score, covered = 0.0, 0
        for g in groups:
            gs = 0.0
            for t in g:
                pat = term_pattern(t)
                gs += 5 * len(pat.findall(title)) + 3 * len(pat.findall(summary))
                gs += 4 * len(pat.findall(aliases)) + 3 * len(pat.findall(did))
                gs += min(len(pat.findall(body)), 5)
            if gs:
                covered += 1
                score += gs
        if not covered:
            continue
        score += 4 * covered * covered / len(groups)
        if status in ("deprecated", "superseded"):
            score *= 0.3
        snippets = []
        for i, line in enumerate(d["text"].splitlines(), 1):
            if i <= d["offset"]:
                continue
            ll = line.lower()
            hits = sum(1 for t in terms if t in ll)
            if hits:
                snippets.append((hits, i, line.strip()[:180]))
        snippets.sort(key=lambda x: (-x[0], x[1]))
        results.append({
            "id": m.get("id", ""), "path": show(p), "title": m.get("title", ""),
            "summary": m.get("summary", ""), "status": status, "type": m.get("type", ""),
            "score": round(score, 1), "weak": score < WEAK_SCORE,
            "snippets": [{"line": i, "text": t} for _, i, t in snippets[:2]],
        })
    results.sort(key=lambda r: (-r["score"], r["id"]))  # id breaks ties: rg returns files in any order
    return results[:n]


def cmd_search(a):
    res = search(" ".join(a.query), n=a.n, domain=a.domain, include_inactive=a.all)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    if not res:
        print("No match in the KB. Try other terms or `bin/keel glossary <term>`. If still nothing: answer 'Not in the KB'.")
        return
    for r in res:
        flag = "" if r["status"] in ("active", "") else "  [" + r["status"].upper() + "]"
        flag += "  [weak]" if r["weak"] else ""
        print("[{}] {}  {}{}".format(r["score"], r["id"], r["path"], flag))
        print("    {} : {}".format(r["title"], r["summary"]))
        for s in r["snippets"]:
            print("    L{}: {}".format(s["line"], s["text"]))
    if all(r["weak"] for r in res):
        print("All matches are weak. If no snippet answers the question, answer 'Not in the KB'.")


# --------------------------------------------------------------------- get
def resolve(ref):
    """Doc id or path inside the KB. Paths outside kb_root are refused, so an agent cannot read other files."""
    p = (ROOT / ref).resolve()
    if p.is_file() and p.is_relative_to(ROOT):
        return p
    cache = INDEX_DIR / "ids.json"
    if cache.exists():
        try:
            hit = json.loads(cache.read_text()).get(ref)
            if hit and (ROOT / hit).is_file():
                return ROOT / hit
        except ValueError:
            pass
    d = id_map().get(ref)
    return d["path"] if d else None


def cmd_get(a):
    p = resolve(a.ref)
    if not p:
        die("no doc with id or path '{}'. Use `bin/keel search` first.".format(a.ref))
    lines = p.read_text(encoding="utf-8").splitlines()
    start, end = 1, len(lines)
    if a.section:
        target = a.section.lower().lstrip("# ").strip()
        found = None
        for i, line in enumerate(lines, 1):
            m = re.match(r"^(#{1,6})\s+(.*)$", line)
            if m and found is None and target in m.group(2).lower():
                found, level = i, len(m.group(1))
                continue
            if found is not None and m and len(m.group(1)) <= level:
                end = i - 1
                break
        if found is None:
            heads = [l for l in lines if re.match(r"^#{1,6}\s", l)]
            die("section not found. Headings: " + " | ".join(h.strip() for h in heads))
        start = found
    elif a.lines:
        s, _, e = a.lines.partition(":")
        if not re.fullmatch(r"\d*", s) or not re.fullmatch(r"\d*", e):
            die("--lines takes START:END, for example 20:60")
        start, end = max(1, int(s or 1)), min(len(lines), int(e or len(lines)))
    print("# " + show(p) + "  (lines {}-{} of {})".format(start, end, len(lines)))
    srcs = as_list(parse_frontmatter("\n".join(lines))[0].get("sources"))
    if srcs:
        print("# sources: " + ", ".join(s if re.match(r"^[a-z]+:", s) else show(ROOT / s) for s in srcs))
    for i in range(start, end + 1):
        print(lines[i - 1])


# ---------------------------------------------------------- glossary/source
def cmd_glossary(a):
    rows = load_glossary()
    if a.term:
        t = " ".join(a.term).lower()
        rows = [r for r in rows if t in r["term"].lower() or any(t in x.lower() for x in r["aliases"])]
    if not rows:
        print("No glossary entry.")
    for r in rows:
        print("{}  [{}]  {}".format(r["term"], ", ".join(r["aliases"]), r["meaning"]))


# Every connector card has the same parts, whatever the tool (https://reyshazni.github.io/keel-kb/reference/doc-format/#connector-cards).
CONNECTOR_FIELDS = ["tool", "scope", "credentials", "last_verified"]
CONNECTOR_SECTIONS = ["What lives here", "How to query", "Rules"]
# ponytail: one fixed re-verify window for every connector; make it per card if some change faster.
VERIFY_DAYS = 90


def is_connector(meta):
    return meta.get("type") == "source" and str(meta.get("tool", "none")).strip() not in ("", "none")


def connector_problems(meta, body):
    """(errors, warnings) for one connector card. Checks the structure only, never the tool itself."""
    errors, warns = [], []
    for k in CONNECTOR_FIELDS:
        if not meta.get(k):
            errors.append("connector card needs '{}'".format(k))
    heads = [h.strip().lower() for h in re.findall(r"^##\s+(.+)$", body, re.M)]
    for sec in CONNECTOR_SECTIONS:
        if sec.lower() not in heads:
            errors.append("connector card needs a '## {}' section".format(sec))
    how = re.search(r"^## How to query\s*$(.*?)(?=^## |\Z)", body, re.M | re.S | re.I)
    if how and "```" not in how.group(1):
        errors.append("'## How to query' needs at least one verified example in a code block")
    lv = str(meta.get("last_verified", ""))
    if re.match(r"^\d{4}-\d{2}-\d{2}$", lv):
        if (today() - dt.date.fromisoformat(lv)).days > VERIFY_DAYS:
            warns.append("connector not verified for {}+ days: run the kb-connect skill again".format(VERIFY_DAYS))
    elif lv:
        errors.append("last_verified must be YYYY-MM-DD")
    if str(meta.get("writes", "false")).lower() == "true":
        warns.append("connector card allows writes")
    return errors, warns


def cmd_source(a):
    cards = [d for d in all_docs() if d["meta"].get("type") == "source"]
    if a.tool:
        want = a.tool.lower()
        hits = [d for d in cards if is_connector(d["meta"]) and want in str(d["meta"].get("tool")).lower()]
        if not hits:
            print("No connector card for '{}'. Before you use this connector, run the kb-connect skill "
                  "(.claude/skills/kb-connect/SKILL.md) to probe it and write its card.".format(a.tool))
            sys.exit(1)
        for d in hits:
            print("# " + show(d["path"]))
            print(d["text"])
        return
    if a.ref:
        p = resolve(a.ref)
        if not p:
            die("no source card '{}'".format(a.ref))
        print(p.read_text(encoding="utf-8"))
        return
    if not cards:
        print("No source cards yet (kb/sources/).")
    for d in cards:
        m = d["meta"]
        print("{}  [{}] {} : {} | system: {} | where: {}{}".format(
            m.get("id"), m.get("classification"), m.get("title"), m.get("summary"),
            m.get("system", "?"), m.get("location", "?"),
            " | tool: " + str(m.get("tool")) if is_connector(m) else ""))


# ---------------------------------------------------------------- duckdb
def _duck(read_only=True):
    try:
        import duckdb  # noqa
    except ImportError:
        die("duckdb not installed. Run: bin/setup")
    if read_only and not DB_PATH.exists():
        die("no data yet. Run `bin/keel index` after setup, or ingest a table: bin/keel ingest <file.xlsx> --domain <d>")
    DATA.mkdir(exist_ok=True)
    if read_only:
        # Queries see only the loaded tables: no file, URL, or extension access, and no SET to undo it.
        return duckdb.connect(str(DB_PATH), read_only=True,
                              config={"enable_external_access": False, "lock_configuration": True})
    return duckdb.connect(str(DB_PATH))


def cmd_schema(a):
    cards = [d for d in all_docs() if d["meta"].get("type") == "data-dictionary"]
    for d in cards:
        m = d["meta"]
        if a.table and m.get("table") != a.table:
            continue
        print("{}  table={}  [{}] {}".format(m.get("id"), m.get("table"), m.get("status"), m.get("summary")))
    if DB_PATH.exists():
        con = _duck()
        tables = [r[0] for r in con.execute("select table_name from information_schema.tables order by 1").fetchall()]
        for t in tables:
            if a.table and t != a.table:
                continue
            cols = con.execute(
                "select column_name, data_type from information_schema.columns where table_name=? order by ordinal_position",
                [t]).fetchall()
            print("\n{}: ".format(t) + ", ".join("{} {}".format(c, ty) for c, ty in cols))


def run_select(q, limit):
    """Run one read-only SELECT on the loaded tables and print it as TSV (see docs/adr/0004)."""
    try:
        import duckdb
    except ImportError:
        die("duckdb not installed. Run: bin/setup")
    q = q.strip().rstrip(";")
    stmts = duckdb.extract_statements(q)
    if len(stmts) != 1:
        die("one statement only")
    if stmts[0].type != duckdb.StatementType.SELECT:
        die("read-only: only SELECT / WITH queries are allowed")
    con = _duck(read_only=True)
    cur = con.execute("select * from ({}) as q limit {}".format(q, int(limit)))
    cols = [c[0] for c in cur.description]
    rows = cur.fetchall()
    print("\t".join(cols))
    for r in rows:
        print("\t".join("" if v is None else str(v) for v in r))
    print("({} rows, limit {})".format(len(rows), limit), file=sys.stderr)


def cmd_sql(a):
    run_select(" ".join(a.query), a.limit)


# ------------------------------------------------------------------ metric
ENGINES = {"keel-sql", "semantic-layer", "sql-view", "external"}


def metric_query(body):
    """The fenced code block under the `## Query` heading of a metric note."""
    m = re.search(r"^## Query\s*$.*?^```[a-z]*\n(.*?)^```", body, re.M | re.S)
    return m.group(1).strip() if m else ""


def find_metrics(ref):
    metrics = [d for d in all_docs() if d["meta"].get("type") == "metric"]
    exact = [d for d in metrics if d["meta"].get("id") == ref]
    if exact:
        return exact
    words = [g for g in expand_terms(ref)]
    def hits(d):
        text = " ".join([d["meta"].get("id", ""), str(d["meta"].get("title", "")),
                         " ".join(as_list(d["meta"].get("aliases")))]).lower()
        return all(any(t in text for t in g) for g in words) if words else False
    return [d for d in metrics if hits(d)]


def cmd_metric(a):
    found = find_metrics(" ".join(a.ref))
    if not found:
        die("no metric matches '{}'. List them with: bin/keel search metric".format(" ".join(a.ref)))
    if len(found) > 1:
        print("More than one metric matches. Ask the user which one they mean:")
        for d in found:
            m = d["meta"]
            print("  {}  : {}".format(m.get("id"), m.get("summary")))
        sys.exit(2)
    for v in (a.start, a.end):
        if v:
            try:
                dt.date.fromisoformat(v)
            except ValueError:
                die("dates must be YYYY-MM-DD, got '{}'".format(v))
    d = found[0]
    m, q = d["meta"], metric_query(d["body"])
    print("# metric {} ({}), unit: {}, engine: {}".format(m.get("id"), m.get("title"), m.get("unit"), m.get("engine")))
    print("# " + str(m.get("summary", "")))
    print("# doc: " + show(d["path"]))
    if m.get("engine") != "keel-sql":
        print("# This metric is answered outside the KB. Run the query below there:")
        for ref in as_list(m.get("uses")):
            print("#   see pointer card: bin/keel source " + ref)
        print(q)
        return
    if not (a.start and a.end):
        print(q)
        print("# Add --from YYYY-MM-DD --to YYYY-MM-DD to run it. --to is exclusive.", file=sys.stderr)
        return
    print("# period: {} to {} (end exclusive)".format(a.start, a.end))
    run_select(q.replace("{start}", "'{}'".format(a.start)).replace("{end}", "'{}'".format(a.end)), 200)


# ------------------------------------------------------------------ index
def cmd_index(a=None, quiet=False):
    docs = all_docs()
    ids = {}
    by_domain = {}
    for d in docs:
        m = d["meta"]
        if m.get("id"):
            ids[m["id"]] = rel(d["path"])
        if m.get("type") in ("source", "data-dictionary", "decision", "metric"):
            continue
        by_domain.setdefault(m.get("domain", "unsorted"), []).append(d)
    INDEX_DIR.mkdir(exist_ok=True)
    (INDEX_DIR / "ids.json").write_text(json.dumps(ids, indent=1, ensure_ascii=False))
    graph = build_graph(docs)
    (INDEX_DIR / "graph.json").write_text(json.dumps(graph, ensure_ascii=False, indent=1), encoding="utf-8")

    stamp = "<!-- GENERATED by `bin/keel index`. Do not edit. -->"
    for dom, ds in by_domain.items():
        folder = KB / "docs" / dom
        if not folder.exists():
            continue
        out = [stamp, "# {} : index".format(dom), "", "| id | type | status | title | summary |",
               "|---|---|---|---|---|"]
        for d in sorted(ds, key=lambda x: str(x["meta"].get("id"))):
            m = d["meta"]
            out.append("| {} | {} | {} | [{}]({}) | {} |".format(
                m.get("id"), m.get("type"), m.get("status"), m.get("title"),
                d["path"].name if d["path"].parent == folder else os.path.relpath(d["path"], folder),
                str(m.get("summary", "")).replace("|", "/")))
        (folder / "INDEX.md").write_text("\n".join(out) + "\n", encoding="utf-8")

    def section(title, typ):
        rows = [d for d in docs if d["meta"].get("type") == typ]
        out = ["", "## " + title, ""]
        if not rows:
            return out + ["(none yet)"]
        for d in rows:
            m = d["meta"]
            out.append("- `{}` {} : {}".format(m.get("id"), m.get("title"), m.get("summary")))
        return out

    top = [stamp, "# {} : root index".format(CFG["name"]), "",
           "Start here. Pick a domain, open its INDEX.md, then open at most 2 docs.", "",
           "| domain | docs | owners | index |", "|---|---|---|---|"]
    for dom in sorted(by_domain):
        ds = by_domain[dom]
        owners = sorted({str(d["meta"].get("owner", "?")) for d in ds})
        top.append("| {} | {} | {} | docs/{}/INDEX.md |".format(dom, len(ds), ", ".join(owners), dom))
    top += section("External sources (pointer cards)", "source")
    top += section("Metrics (answer with `bin/keel metric`)", "metric")
    top += section("Data tables (query with `bin/keel sql`)", "data-dictionary")
    top += section("Decisions", "decision")
    (KB / "index.md").write_text("\n".join(top) + "\n", encoding="utf-8")

    reg = ["# GENERATED by `bin/keel index` from kb/sources/*.md. Future MCP routing table.", "sources:"]
    for d in docs:
        m = d["meta"]
        if m.get("type") != "source":
            continue
        reg.append("  - id: {}".format(m.get("id")))
        for k in ("title", "system", "location", "access", "owner", "classification", "system_of_record",
                  "tool", "scope", "credentials", "last_verified"):
            if m.get(k):
                reg.append("    {}: \"{}\"".format(k, str(m.get(k)).replace('"', "'")))
    (ROOT / "registry.yaml").write_text("\n".join(reg) + "\n", encoding="utf-8")
    tables = load_tables(docs)
    if not quiet:
        print("indexed {} docs across {} domains; graph {} nodes, {} edges; mode: {}".format(
            len(docs), len(by_domain), len(graph["nodes"]), len(graph["edges"]), CFG["mode"]))
        print(tables)


def load_tables(docs):
    """Rebuild data/kb.duckdb from the raw files named by data-dictionary cards, so a fresh clone can `keel sql`."""
    cards = [d["meta"] for d in docs if d["meta"].get("type") == "data-dictionary" and d["meta"].get("table")]
    if not cards:
        return "tables: none"
    try:
        import duckdb  # noqa
    except ImportError:
        return "tables: skipped, duckdb not installed (run bin/setup)"
    out = []
    for m in cards:
        raw = next((ROOT / s for s in as_list(m.get("sources")) if (ROOT / s).is_file()), None)
        if raw is None:
            out.append("{} (no raw file)".format(m["table"]))
            continue
        _, n, _ = ingest_table(raw, m.get("domain"), m.get("sheet") or None, m["table"])
        out.append("{} ({} rows)".format(m["table"], n))
    return "tables: " + ", ".join(out)


# ------------------------------------------------------------------- lint
def read_manifest():
    if not MANIFEST.exists():
        return []
    with open(MANIFEST, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def luhn(digits):
    total = 0
    for i, d in enumerate(reversed(digits)):
        d = int(d) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


def pii_scan(text):
    found = []
    for level, rules in (("error", PII_ERRORS), ("warn", PII_WARNINGS)):
        for name, pat, check in rules:
            hits = (m.group(0) for m in pat.finditer(text))
            if check == "luhn":
                hits = (h for h in hits if luhn(re.sub(r"\D", "", h)))
            if any(True for _ in hits):
                found.append((level, name))
    return found


def missing_fields(meta, mode=None):
    required = REQUIRED if (mode or CFG["mode"]) == "git" else REQUIRED_LOCAL
    return [k for k in required if k not in meta or meta[k] in ("", None) or (k != "sources" and meta[k] == [])]


def cmd_lint(a):
    errors, warns = [], []
    docs = all_docs(include_archive=True)
    seen = {}
    ids = {d["meta"].get("id") for d in docs}
    for d in docs:
        m, r = d["meta"], rel(d["path"])
        if not m:
            errors.append(r + ": missing frontmatter")
            continue
        errors += ["{}: missing '{}'".format(r, k) for k in missing_fields(m)]
        did = m.get("id", "")
        if did:
            if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", str(did)):
                errors.append("{}: id '{}' must be lowercase-kebab".format(r, did))
            if did in seen:
                errors.append("{}: duplicate id '{}' (also {})".format(r, did, seen[did]))
            seen[did] = r
        if CFG["domains"] and m.get("domain") and m["domain"] not in CFG["domains"]:
            errors.append("{}: domain '{}' not in keel.yaml domains {}".format(r, m["domain"], CFG["domains"]))
        if m.get("type") and m["type"] not in TYPES:
            errors.append("{}: type '{}' not in {}".format(r, m["type"], sorted(TYPES)))
        if m.get("status") and m["status"] not in STATUSES:
            errors.append("{}: status '{}' not in {}".format(r, m["status"], sorted(STATUSES)))
        c = m.get("classification")
        if c == "restricted":
            errors.append("{}: restricted content must not live in this repo".format(r))
        elif c and c not in CLASSES:
            errors.append("{}: classification '{}' not in {}".format(r, c, sorted(CLASSES)))
        if is_connector(m):
            ce, cw = connector_problems(m, d["body"])
            errors += ["{}: {}".format(r, e) for e in ce]
            warns += ["{}: {}".format(r, w) for w in cw]
        if m.get("type") == "metric":
            if m.get("engine") not in ENGINES:
                errors.append("{}: metric engine '{}' not in {}".format(r, m.get("engine"), sorted(ENGINES)))
            if not m.get("unit"):
                errors.append("{}: metric needs a unit, for example USD or orders".format(r))
            q = metric_query(d["body"])
            if not q:
                errors.append("{}: metric needs a ## Query section with a code block".format(r))
            elif m.get("engine") == "keel-sql" and not ("{start}" in q and "{end}" in q):
                errors.append("{}: keel-sql metric query must filter on {{start}} and {{end}}".format(r))
        for k in ("last_reviewed", "review_by"):
            v = m.get(k)
            if v and not re.match(r"^\d{4}-\d{2}-\d{2}$", str(v)):
                errors.append("{}: {} must be YYYY-MM-DD".format(r, k))
        rb = m.get("review_by")
        if rb and re.match(r"^\d{4}-\d{2}-\d{2}$", str(rb)) and m.get("status") == "active":
            if dt.date.fromisoformat(rb) < today():
                warns.append("{}: STALE, review_by {} passed (owner: {})".format(r, rb, m.get("owner")))
        if m.get("status") == "superseded":
            sb = m.get("superseded_by")
            if not sb or sb not in ids:
                errors.append("{}: superseded but superseded_by '{}' is not a known id".format(r, sb))
        if CFG["mode"] == "git" and m.get("type") != "source" and m.get("status") == "active" and not as_list(m.get("sources")):
            errors.append("{}: active doc needs at least one entry in sources".format(r))
        for s in as_list(m.get("sources")):
            if re.match(r"^(https?://|gdrive:|sheet:|db:)", s):
                continue
            if not (ROOT / s).exists():
                errors.append("{}: source '{}' does not exist".format(r, s))
        for link in re.findall(r"\]\(([^)#\s]+\.md)(?:#[^)]*)?\)", d["body"]):
            if not re.match(r"^https?://", link) and not (d["path"].parent / link).exists():
                errors.append("{}: broken link {}".format(r, link))
        for rel_name in RELATIONS:
            for ref in as_list(m.get(rel_name)):
                if ref and ref not in ids:
                    errors.append("{}: {} -> unknown id '{}'".format(r, rel_name, ref))
        for ref in re.findall(r"\[\[([a-z0-9-]+)\]\]", d["body"]):
            if ref not in ids:
                errors.append("{}: unknown [[{}]]".format(r, ref))
        if m.get("status") == "active" and re.search(r"\bTODO\b", d["text"]):
            errors.append("{}: active doc still contains TODO (fill it or set status: draft)".format(r))
        words = len(d["body"].split())
        if words > 1500:
            warns.append("{}: {} words, split into atomic docs (target < 800)".format(r, words))
        for level, name in pii_scan(d["text"]):
            (errors if level == "error" else warns).append("{}: possible {}".format(r, name))
    chat = RAW / "chat"
    if chat.exists():
        for p in chat.rglob("*.md"):
            for level, name in pii_scan(p.read_text(encoding="utf-8", errors="replace")):
                (errors if level == "error" else warns).append("{}: possible {}".format(rel(p), name))
    listed = set()
    for row in read_manifest():
        p = ROOT / row["path"]
        listed.add(row["path"])
        if not p.exists():
            errors.append("raw: {} listed in MANIFEST but missing".format(row["path"]))
        elif sha256(p) != row["sha256"]:
            errors.append("raw: {} was MODIFIED (raw/ is immutable; add a new file instead)".format(row["path"]))
    if RAW.exists():
        for p in RAW.rglob("*"):
            if p.is_file() and p.name not in ("MANIFEST.csv", ".gitkeep") and rel(p) not in listed:
                warns.append("raw: {} not in MANIFEST (use keel ingest / keel capture)".format(rel(p)))
    for w in warns:
        print("WARN  " + w)
    for e in errors:
        print("ERROR " + e)
    print("lint: {} docs, {} errors, {} warnings".format(len(docs), len(errors), len(warns)))
    if errors:
        sys.exit(1)


def cmd_stale(a):
    rows = []
    for d in all_docs():
        m = d["meta"]
        rb = str(m.get("review_by", ""))
        if m.get("status") == "active" and re.match(r"^\d{4}-\d{2}-\d{2}$", rb):
            days = (dt.date.fromisoformat(rb) - today()).days
            if days <= a.within:
                rows.append((days, m.get("owner"), m.get("id"), rel(d["path"])))
    for days, owner, did, p in sorted(rows):
        print("{:>5}d  {:<18} {}  {}".format(days, str(owner), did, p))
    if not rows:
        print("Nothing due for review within {} days.".format(a.within))



# ------------------------------------------------------------------ graph
def build_graph(docs=None):
    """Nodes: docs + glossary terms. Edges: typed frontmatter relations, [[id]] links, term mentions."""
    docs = docs if docs is not None else all_docs()
    nodes, edges = {}, []
    for d in docs:
        m = d["meta"]
        if not m.get("id"):
            continue
        nodes[m["id"]] = {"kind": m.get("type", "doc"), "title": m.get("title", ""),
                          "summary": m.get("summary", ""), "status": m.get("status", ""),
                          "domain": m.get("domain", ""), "path": rel(d["path"])}
    for d in docs:
        m = d["meta"]
        src = m.get("id")
        if not src:
            continue
        for rel_name in RELATIONS:
            for dst in as_list(m.get(rel_name)):
                if dst in nodes:
                    edges.append((src, rel_name, dst))
        for dst in sorted(set(re.findall(r"\[\[([a-z0-9-]+)\]\]", d["body"]))):
            if dst in nodes and dst != src and (src, "related", dst) not in edges:
                edges.append((src, "links_to", dst))
    glossary_id = next((i for i, n in nodes.items() if n["path"].endswith("kb/glossary.md")), None)
    for row in load_glossary():
        tid = "term:" + row["term"]
        names = [row["term"]] + row["aliases"]
        pats = [re.compile(r"(?<!\w)" + re.escape(n) + r"(?!\w)", re.I) for n in names if len(n) > 1]
        hits = []
        for d in docs:
            did = d["meta"].get("id")
            if not did or did == glossary_id:
                continue
            text = " ".join([str(d["meta"].get("title", "")), " ".join(as_list(d["meta"].get("aliases"))), d["body"]])
            if any(p.search(text) for p in pats):
                hits.append(did)
        if hits:
            nodes[tid] = {"kind": "term", "title": row["term"], "summary": row["meaning"],
                          "status": "", "domain": "", "path": "kb/glossary.md"}
            edges += [(h, "mentions", tid) for h in hits]
    return {"nodes": nodes, "edges": edges}


def load_graph():
    f = INDEX_DIR / "graph.json"
    if f.exists():
        try:
            g = json.loads(f.read_text(encoding="utf-8"))
            g["edges"] = [tuple(e) for e in g["edges"]]
            return g
        except ValueError:
            pass
    return build_graph()


def _graph_node(g, ref):
    if ref in g["nodes"]:
        return ref
    t = "term:" + ref
    for nid in g["nodes"]:
        if nid.lower() == t.lower():
            return nid
    for row in load_glossary():
        if ref.lower() in [row["term"].lower()] + [a.lower() for a in row["aliases"]]:
            if "term:" + row["term"] in g["nodes"]:
                return "term:" + row["term"]
            die("'{}' is in the glossary ({}) but no doc mentions it yet.".format(ref, row["term"]))
    die("'{}' is not a doc id or glossary term in the graph. Use `bin/keel search` first.".format(ref))


def _fmt(g, nid):
    n = g["nodes"].get(nid, {})
    flag = "" if n.get("status") in ("active", "") else " [" + str(n.get("status")).upper() + "]"
    return "{}{} : {}".format(nid, flag, n.get("summary") or n.get("title", ""))


def cmd_graph(a):
    g = load_graph()
    if a.action == "build":
        INDEX_DIR.mkdir(exist_ok=True)
        g = build_graph()
        (INDEX_DIR / "graph.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
        print("graph: {} nodes, {} edges".format(len(g["nodes"]), len(g["edges"])))
        return
    if a.action == "neighbors":
        if not a.ref:
            die("usage: bin/keel graph neighbors <id|term> [--depth 2] [--rel depends_on]")
        start = _graph_node(g, a.ref)
        print(_fmt(g, start))
        seen, frontier = {start}, [start]
        for depth in range(1, a.depth + 1):
            nxt = []
            for cur in frontier:
                shown = 0
                for s_, r_, d_ in g["edges"]:
                    if shown >= a.limit:
                        print("{}... more, narrow with --rel".format("  " * (depth + 1)))
                        break
                    if a.rel and r_ != a.rel:
                        continue
                    if s_ == cur and d_ not in seen:
                        print("{}{} --{}--> {}".format("  " * depth, cur if depth > 1 else "", r_, _fmt(g, d_)))
                        seen.add(d_); nxt.append(d_); shown += 1
                    elif d_ == cur and s_ not in seen:
                        print("{}{} <--{}-- {}".format("  " * depth, cur if depth > 1 else "", r_, _fmt(g, s_)))
                        seen.add(s_); nxt.append(s_); shown += 1
            frontier = nxt[: a.limit]
        if len(seen) == 1:
            print("  (no connections)")
        return
    if a.action == "path":
        if not a.ref or not a.to:
            die("usage: bin/keel graph path <from> --to <to>")
        s0, t0 = _graph_node(g, a.ref), _graph_node(g, a.to)
        def bfs(edges):
            adj = {}
            for s_, r_, d_ in edges:
                adj.setdefault(s_, []).append((d_, "--{}-->".format(r_)))
                adj.setdefault(d_, []).append((s_, "<--{}--".format(r_)))
            prev, queue = {s0: None}, [s0]
            while queue:
                cur = queue.pop(0)
                if cur == t0:
                    break
                for nb, label in adj.get(cur, []):
                    if nb not in prev:
                        prev[nb] = (cur, label); queue.append(nb)
            return prev
        # Prefer explicit relations; fall back to shared-term (mentions) hops only if needed.
        prev = bfs([e for e in g["edges"] if e[1] != "mentions"])
        if t0 not in prev:
            prev = bfs(g["edges"])
        if t0 not in prev:
            print("No path between {} and {}.".format(s0, t0)); return
        chain, cur = [], t0
        while prev[cur]:
            p_, label = prev[cur]; chain.append((p_, label, cur)); cur = p_
        print(_fmt(g, s0))
        for p_, label, c_ in reversed(chain):
            print("  {} {}".format(label, _fmt(g, c_)))
        return
    if a.action == "orphans":
        linked = {x for s_, _, d_ in g["edges"] for x in (s_, d_)}
        rows = [n for n, v in g["nodes"].items()
                if v["kind"] != "term" and n not in linked and not v["path"].endswith("glossary.md")]
        print("\n".join(_fmt(g, n) for n in sorted(rows)) or "No orphan docs.")
        return
    if a.action == "export":
        if a.format == "json":
            print(json.dumps(g, ensure_ascii=False, indent=1)); return
        safe = lambda x: re.sub(r"[^A-Za-z0-9_]", "_", x)
        if a.format == "mermaid":
            print("graph LR")
            for nid, n in g["nodes"].items():
                label = str(n.get("title") or nid).replace('"', "'")
                shape = '(("{}"))' if n["kind"] == "term" else '["{}"]'
                print("  {}{}".format(safe(nid), shape.format(label)))
            for s_, r_, d_ in g["edges"]:
                print("  {} -->|{}| {}".format(safe(s_), r_, safe(d_)))
        else:
            print("digraph kb {\n  rankdir=LR;")
            for nid, n in g["nodes"].items():
                print('  "{}" [label="{}"{}];'.format(nid, str(n.get("title") or nid).replace('"', "'"),
                                                      ", shape=ellipse" if n["kind"] == "term" else ", shape=box"))
            for s_, r_, d_ in g["edges"]:
                print('  "{}" -> "{}" [label="{}"];'.format(s_, d_, r_))
            print("}")

# ----------------------------------------------------------------- ingest
def manifest_add(path, origin, classification):
    new = not MANIFEST.exists()
    RAW.mkdir(exist_ok=True)
    with open(MANIFEST, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["path", "sha256", "origin", "ingested_at", "classification"])
        w.writerow([rel(path), sha256(path), origin, dt.datetime.now().isoformat(timespec="seconds"), classification])


def store_raw(src, domain, classification):
    src = Path(src).expanduser().resolve()
    if not src.is_file():
        die("file not found: {}".format(src))
    dest_dir = RAW / domain
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    digest = sha256(src)
    if dest.exists():
        if sha256(dest) == digest:
            print("already in raw/: " + rel(dest))
            return dest
        dest = dest_dir / "{}-{}{}".format(src.stem, today().isoformat(), src.suffix)
        if dest.exists():
            die("a different version already exists at " + rel(dest))
    shutil.copy2(src, dest)
    manifest_add(dest, "file:" + src.name, classification)
    print("stored original: " + rel(dest))
    return dest


def convert_to_markdown(path):
    ext = path.suffix.lower()
    if ext in (".md", ".txt"):
        return path.read_text(encoding="utf-8", errors="replace"), "copy"
    if shutil.which("markitdown"):
        out = subprocess.run(["markitdown", str(path)], capture_output=True, text=True)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout, "markitdown"
    if shutil.which("docling"):
        tmp = INBOX / ".docling"
        tmp.mkdir(parents=True, exist_ok=True)
        out = subprocess.run(["docling", "--to", "md", "--output", str(tmp), str(path)], capture_output=True, text=True)
        md = tmp / (path.stem + ".md")
        if out.returncode == 0 and md.exists():
            return md.read_text(encoding="utf-8"), "docling"
    if ext == ".pdf" and shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True)
        if out.returncode == 0:
            return out.stdout, "pdftotext"
    return None, None


def ingest_table(raw_path, domain, sheet, table):
    con = _duck(read_only=False)
    p = str(raw_path).replace("'", "''")
    if raw_path.suffix.lower() in (".xlsx",):
        con.execute("INSTALL excel; LOAD excel;")
        args = "'{}', header=true".format(p) + (", sheet='{}'".format(sheet.replace("'", "''")) if sheet else "")
        src = "read_xlsx({})".format(args)
    else:
        src = "read_csv_auto('{}')".format(p)
    con.execute("CREATE OR REPLACE TABLE {} AS SELECT * FROM {}".format(table, src))
    cols = con.execute("select column_name, data_type from information_schema.columns where table_name=? order by ordinal_position", [table]).fetchall()
    n = con.execute("select count(*) from {}".format(table)).fetchone()[0]
    con.close()
    return cols, n, src


def _pii_gate(text, what):
    errs = [n for lvl, n in pii_scan(text) if lvl == "error"]
    warns = [n for lvl, n in pii_scan(text) if lvl == "warn"]
    if errs:
        return "blocked: {} contains possible {}. Personal data and credentials stay in their system of record; " \
               "add a pointer card instead (bin/keel new source ...).".format(what, ", ".join(errs))
    if warns:
        print("WARNING: {} may contain {}. Review before writing docs.".format(what, ", ".join(warns)))
    return None


def cmd_ingest(a):
    domain = slugify(a.domain)
    src = Path(a.file).expanduser().resolve()
    if not src.is_file():
        die("file not found: {}".format(src))
    INBOX.mkdir(exist_ok=True)
    ext = src.suffix.lower()
    if ext in (".xlsx", ".csv"):
        table = slugify(a.table or src.stem).replace("-", "_")
        cols, n, _ = ingest_table(src, domain, a.sheet, table)
        con = _duck(read_only=False)
        sample = "\n".join(" ".join("" if v is None else str(v) for v in r)
                           for r in con.execute("select * from {} limit 5000".format(table)).fetchall())
        reason = _pii_gate(sample, src.name)
        if reason:
            con.execute("drop table {}".format(table))
            con.close()
            die(reason)
        con.close()
        raw_path = store_raw(src, domain, a.classification)
        card = KB / "data-dictionary" / (table.replace("_", "-") + ".md")
        if card.exists():
            print("table {} reloaded ({} rows); card exists: {}".format(table, n, rel(card)))
            return
        card.parent.mkdir(parents=True, exist_ok=True)
        lines = ["---", "id: data-{}".format(table.replace("_", "-")), "title: {} (table)".format(src.stem),
                 "summary: TODO one line, what this table answers", "type: data-dictionary", "domain: " + domain,
                 "owner: TODO", "status: draft", "classification: " + a.classification,
                 "sources: [{}]".format(rel(raw_path)), "table: " + table,
                 "sheet: " + (a.sheet or ""), "last_reviewed: " + today().isoformat(),
                 "review_by: " + review_by_date().isoformat(), "aliases: []", "---", "",
                 "# {} : data dictionary".format(table), "",
                 "Loaded from `{}` ({} rows). Query with `bin/keel sql \"select ... from {}\"`.".format(rel(raw_path), n, table),
                 "", "| column | type | meaning (TODO) |", "|---|---|---|"]
        lines += ["| {} | {} | |".format(c, t) for c, t in cols]
        lines += ["", "## Verified example questions", "", "- TODO: question -> SQL that answers it", ""]
        card.write_text("\n".join(lines), encoding="utf-8")
        print("loaded table {} ({} rows). Draft card: {}".format(table, n, rel(card)))
        return
    md, tool = convert_to_markdown(src)
    if md is None:
        die("no converter found. Run: bin/setup")
    reason = _pii_gate(md, src.name)
    if reason:
        die(reason)
    raw_path = store_raw(src, domain, a.classification)
    draft = INBOX / (slugify(src.stem) + ".md")
    header = "<!-- DRAFT from {} via {} on {}. Rewrite into kb/docs/{}/ with frontmatter, then delete this draft. -->\n\n".format(
        rel(raw_path), tool, today().isoformat(), domain)
    draft.write_text(header + md, encoding="utf-8")
    print("draft ({} words, via {}): {}".format(len(md.split()), tool, rel(draft)))


def cmd_capture(a):
    text = sys.stdin.read().strip()
    if not text:
        die("pipe the user's exact words on stdin")
    for level, name in pii_scan(text):
        if level == "error":
            die("blocked: input contains a possible {}. Remove it first.".format(name))
    folder = RAW / "chat"
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / "{}-{}.md".format(today().isoformat(), slugify(a.title))
    i = 2
    while p.exists():
        p = folder / "{}-{}-{}.md".format(today().isoformat(), slugify(a.title), i)
        i += 1
    body = "---\ncaptured_at: {}\nauthor: {}\nvia: agent chat\ntitle: {}\n---\n\n{}\n".format(
        dt.datetime.now().isoformat(timespec="seconds"), a.author, a.title, text)
    p.write_text(body, encoding="utf-8")
    manifest_add(p, "chat:" + a.author, "internal")
    print("captured: " + rel(p))


# ---------------------------------------------------------------- new/eval
def cmd_new(a):
    tpl = TEMPLATES / "{}.md".format(a.type)
    if not tpl.exists():
        die("no template for type '{}'. Have: {}".format(a.type, ", ".join(p.stem for p in TEMPLATES.glob("*.md"))))
    domain = slugify(a.domain)
    slug = slugify(a.slug)
    did = "{}-{}".format(domain, slug)
    if did in id_map():
        die("id {} already exists".format(did))
    folder = {"source": KB / "sources" / domain, "data-dictionary": KB / "data-dictionary",
              "metric": KB / "metrics", "connector": KB / "sources" / domain,
              "decision": KB / "decisions" / str(today().year)}.get(a.type, KB / "docs" / domain)
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / (slug + ".md")
    text = tpl.read_text(encoding="utf-8")
    text = (text.replace("{{id}}", did).replace("{{domain}}", domain)
            .replace("{{today}}", today().isoformat())
            .replace("{{review_by}}", review_by_date().isoformat()))
    dest.write_text(text, encoding="utf-8")
    print(rel(dest))


def cmd_eval(a):
    f = EVALS
    if not f.exists():
        print("No eval cases yet. Add questions to evals/golden.jsonl, see https://reyshazni.github.io/keel-kb/guides/start-your-own-kb/.")
        return
    cases = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("//")]
    hits, rr, misses, total = 0, 0.0, [], 0
    for c in cases:
        expect = set(as_list(c.get("expect_ids")))
        if not expect:
            continue
        total += 1
        ids = [r["id"] for r in search(c["q"], n=a.k)]
        rank = next((i for i, x in enumerate(ids, 1) if x in expect), None)
        if rank:
            hits += 1
            rr += 1.0 / rank
        else:
            misses.append((c["q"], sorted(expect), ids))
    if not total:
        print("no cases with expect_ids yet")
        return
    recall = hits / total
    print("retrieval recall@{}: {:.0%} ({}/{})   MRR: {:.2f}".format(a.k, recall, hits, total, rr / total))
    for q, exp, got in misses:
        print("MISS  {!r}\n      expected {}  got {}".format(q, exp, got))
    if recall < a.min:
        sys.exit(1)


# ------------------------------------------------------------------- main
def main(argv=None):
    p = argparse.ArgumentParser(prog="keel", description="keel-kb knowledge base CLI ({})".format(CFG["name"]))
    p.add_argument("--version", action="version", version="keel " + __version__)
    sp = p.add_subparsers(dest="cmd", required=True)

    s = sp.add_parser("search", help="find docs (snippets first, cheap)")
    s.add_argument("query", nargs="+")
    s.add_argument("-n", type=int, default=5)
    s.add_argument("--domain")
    s.add_argument("--all", action="store_true", help="include archived")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_search)

    s = sp.add_parser("get", help="read a doc by id or path, optionally one section")
    s.add_argument("ref")
    s.add_argument("--section")
    s.add_argument("--lines", help="e.g. 20:60")
    s.set_defaults(fn=cmd_get)

    s = sp.add_parser("glossary", help="look up terms and their aliases in every language")
    s.add_argument("term", nargs="*")
    s.set_defaults(fn=cmd_glossary)

    s = sp.add_parser("source", help="list or show pointer and connector cards for external systems")
    s.add_argument("ref", nargs="?")
    s.add_argument("--tool", help="find the connector card for a tool, e.g. postgres; exit 1 if none")
    s.set_defaults(fn=cmd_source)

    s = sp.add_parser("schema", help="list data tables and their columns")
    s.add_argument("table", nargs="?")
    s.set_defaults(fn=cmd_schema)

    s = sp.add_parser("metric", help="a defined metric: show it, or run it for a period")
    s.add_argument("ref", nargs="+", help="metric id, or a word such as 'sales'")
    s.add_argument("--from", dest="start", help="period start, YYYY-MM-DD")
    s.add_argument("--to", dest="end", help="period end, YYYY-MM-DD, exclusive")
    s.set_defaults(fn=cmd_metric)

    s = sp.add_parser("sql", help="read-only SQL over ingested Excel/CSV tables")
    s.add_argument("query", nargs="+")
    s.add_argument("--limit", type=int, default=200)
    s.set_defaults(fn=cmd_sql)

    s = sp.add_parser("graph", help="traverse relations: neighbors, path, orphans, export, build")
    s.add_argument("action", choices=["neighbors", "path", "orphans", "export", "build"])
    s.add_argument("ref", nargs="?", help="doc id or glossary term")
    s.add_argument("--to", help="target for `path`")
    s.add_argument("--depth", type=int, default=1)
    s.add_argument("--rel", choices=sorted(list(RELATIONS) + ["links_to", "mentions"]))
    s.add_argument("--limit", type=int, default=15, help="max nodes expanded per depth level")
    s.add_argument("--format", choices=["mermaid", "dot", "json"], default="mermaid")
    s.set_defaults(fn=cmd_graph)

    s = sp.add_parser("index", help="regenerate INDEX.md files, kb/index.md, registry.yaml")
    s.set_defaults(fn=cmd_index)

    s = sp.add_parser("lint", help="validate frontmatter, links, raw immutability, PII")
    s.set_defaults(fn=cmd_lint)

    s = sp.add_parser("stale", help="docs due for review")
    s.add_argument("--within", type=int, default=30)
    s.set_defaults(fn=cmd_stale)

    s = sp.add_parser("ingest", help="store original in raw/, convert to an inbox draft or a DuckDB table")
    s.add_argument("file")
    s.add_argument("--domain", required=True)
    s.add_argument("--classification", default="internal", choices=sorted(CLASSES))
    s.add_argument("--sheet")
    s.add_argument("--table")
    s.set_defaults(fn=cmd_ingest)

    s = sp.add_parser("capture", help="save the user's exact chat words (stdin) as a raw source")
    s.add_argument("--title", required=True)
    s.add_argument("--author", default=os.environ.get("USER", "unknown"))
    s.set_defaults(fn=cmd_capture)

    s = sp.add_parser("new", help="create a doc from a template with a stable id")
    s.add_argument("type", help="note | metric | sop | policy | guide | faq | reference | decision | source | data-dictionary")
    s.add_argument("--domain", required=True)
    s.add_argument("--slug", required=True)
    s.set_defaults(fn=cmd_new)

    s = sp.add_parser("eval", help="retrieval regression test on evals/golden.jsonl (no LLM tokens)")
    s.add_argument("-k", type=int, default=5)
    s.add_argument("--min", type=float, default=0.8)
    s.set_defaults(fn=cmd_eval)

    a = p.parse_args(argv)
    try:
        a.fn(a)
    except Exception as e:
        if type(e).__module__.lstrip("_").startswith("duckdb"):
            die(str(e).splitlines()[0])
        raise


if __name__ == "__main__":
    main()
