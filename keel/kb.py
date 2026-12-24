"""The knowledge base on disk: keel.yaml, paths, docs, and the glossary."""

import contextlib
import datetime as dt
import getpass
import json
import re
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass, fields
from functools import cached_property
from pathlib import Path
from typing import Self

from keel.agents import AGENTS
from keel.errors import KeelError
from keel.frontmatter import Meta, as_list, parse_frontmatter
from keel.pii import ACTIONS, MASK_STYLES, Finding, Level, Masking, PiiScanner, load_pii
from keel.text import unfenced_lines

PACKAGE = Path(__file__).resolve().parent
CONFIG = "keel.yaml"
API_VERSION = 1  # keel.yaml apiVersion keel/v1, the layout of the KB this keel reads
MODES = ("git", "local")
PUBLISH = ("pr", "push")  # how keel propose sends an approved change in git mode
# Lowest to highest. "restricted" never lives in a KB.
CLASSIFICATIONS = ("public", "internal", "confidential")
STATUSES = frozenset({"draft", "active", "deprecated", "superseded", "archived"})
SKIP_NAMES = frozenset({"index.md", "README.md"})
GENERATED_INDEX = re.compile(r"^INDEX(-\d+)?\.md$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EXTERNAL_SOURCE = re.compile(r"^(https?://|gdrive:|sheet:|db:|repo:)")
# A file in a git repository at one commit: repo:<remote>@<sha, 40 or 64 hex>:<path>[#L10-L20].
PINNED_REPO = re.compile(r"^repo:\S+@(?:[0-9a-f]{40}|[0-9a-f]{64}):[^\s#]+(#L\d+(-L\d+)?)?$")
_DRIVE_PATH = re.compile(r"^[A-Za-z]:[\\/]")
_INLINE_CODE = re.compile(r"`[^`\n]*`")
_META_CHARS = re.compile(r"[:#\[\]{},\"'`]")
_NAME_CHARS = 60
_GLOSSARY_RULE = re.compile(r"^\|\s*-")
_GLOSSARY_CELLS = 3
_LAST_SAFE_DAY = 28
_DEFAULT_REVIEW_MONTHS = 6


def is_skipped(name: str) -> bool:
    """Tell generated INDEX files and READMEs apart from docs."""
    return name in SKIP_NAMES or GENERATED_INDEX.match(name) is not None


def check_agents(agents: tuple[str, ...], where: str) -> None:
    unknown = sorted(set(agents) - set(AGENTS))
    if unknown:
        msg = f"{where}: unknown agent {', '.join(unknown)}. Use any of {', '.join(AGENTS)}"
        raise KeelError(msg)


def user_name(cwd: Path) -> str:
    """Who is writing: git's user.name for this folder, else the login name, else "unknown"."""
    git = shutil.which("git")
    out = (
        subprocess.run(
            [git, "config", "user.name"], cwd=cwd, capture_output=True, text=True, check=False
        ).stdout
        if git and cwd.is_dir()
        else ""
    )
    try:
        login = getpass.getuser()
    except (OSError, KeyError):  # no USER or LOGNAME, and no passwd entry
        login = ""
    names = (plain_value(out)[:_NAME_CHARS], plain_value(login)[:_NAME_CHARS])
    return next((n for n in names if n), "unknown")


def plain_value(text: str) -> str:
    """One line, without the characters that change the meaning of a frontmatter value."""
    return " ".join(_META_CHARS.sub(" ", text).split())


def today() -> dt.date:
    return dt.datetime.now(dt.UTC).astimezone().date()


def parse_date(value: str) -> dt.date | None:
    """Return the day a YYYY-MM-DD value names, or None when it is not a real day."""
    if DATE.match(value):
        with contextlib.suppress(ValueError):
            return dt.date.fromisoformat(value)
    return None


def _text(raw: Meta, key: str, default: str) -> str:
    value = raw.get(key)
    return value if isinstance(value, str) and value else default


def _whole(raw: Meta, key: str, default: int, least: int = 0) -> int:
    """Read a whole number of at least `least`, or name the key that holds something else."""
    text = _text(raw, key, str(default))
    if not text.isdigit() or int(text) < least:
        msg = f"keel.yaml {key}: must be a whole number of {least} or more"
        raise KeelError(msg)
    return int(text)


def _items(raw: Meta, key: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """Read a list key; an empty value stays empty, only a missing key takes the default."""
    return tuple(as_list(raw[key])) if key in raw else default


def _number(raw: Meta, key: str, default: float) -> float:
    """Read a number of 0 or more, such as 0.3, or name the key that holds something else."""
    text = _text(raw, key, str(default))
    try:
        value = float(text)
    except ValueError:
        value = -1.0
    if value < 0:
        msg = f"keel.yaml {key}: must be a number of 0 or more"
        raise KeelError(msg)
    return value


@dataclass(frozen=True)
class SearchSettings:
    """How keel search ranks, each read from the search: block of keel.yaml."""

    results: int = 5  # hits shown when -n is not given
    weak_score: float = 3  # a hit below this BM25F score is marked weak
    rrf_k: int = 60  # merging --also queries: rank r in one list adds 1 / (rrf_k + r)
    # BM25F field weights: a match in the field counts this many body matches (docs/adr/0013).
    title_weight: float = 5
    alias_weight: float = 4
    summary_weight: float = 3
    id_weight: float = 3
    # Length normalization per field, 0 (none) to 1 (full), and term saturation k1.
    title_b: float = 0.75
    alias_b: float = 0.75
    summary_b: float = 0.75
    id_b: float = 0.75
    body_b: float = 0.75
    k1: float = 1.2
    candidates: int = 1000  # docs that plain bm25() hands to BM25F per search
    inactive_factor: float = 0.3  # score multiplier for deprecated and superseded docs

    @classmethod
    def load(cls, raw: Meta) -> Self:
        values: dict[str, float] = {}
        for field in fields(cls):
            key, default = f"search.{field.name}", getattr(cls, field.name)
            if isinstance(default, int):
                values[field.name] = _whole(raw, key, default, 1)
            else:
                values[field.name] = _number(raw, key, default)
        return cls(**values)  # type: ignore[arg-type]


# keel 0.0.x keys and pack names, read until keel migrate rewrites keel.yaml.
LEGACY_KEYS = {
    "pii_packs": "masking.packs",
    "pii_errors": "masking.errors",
    "pii_warnings": "masking.warnings",
    "pii_mask": "masking.style",
    "pii_mask_keep": "masking.keep",
    "pii_allow": "masking.allow",
}
LEGACY_PACKS = {"default": ("secrets", "payment"), "id": ("indonesia",)}


def legacy_keys(raw: Meta) -> list[str]:
    """Return the keel.yaml keys of keel 0.0.x that keel migrate rewrites."""
    return [key for key in (*LEGACY_KEYS, "languages", "format") if key in raw]


def current_packs(names: tuple[str, ...]) -> tuple[str, ...]:
    """Translate the pack names of keel 0.0.x, such as default, to the current ones."""
    return tuple(dict.fromkeys(n for name in names for n in LEGACY_PACKS.get(name, (name,))))


def _with_current_keys(raw: Meta) -> Meta:
    """Read old pii_* keys as their masking.* keys when the masking block does not set them."""
    current = dict(raw)
    for old, new in LEGACY_KEYS.items():
        if old in raw and new not in raw:
            current[new] = raw[old]
    return current


@dataclass(frozen=True)
class MaskingSettings:
    """What keel does with secrets and personal data, read from the masking: block of keel.yaml."""

    packs: tuple[str, ...] = ("secrets", "payment")
    errors: str = "block"  # what an error rule (secrets, card numbers) does on a match
    warnings: str = "warn"  # what a warning rule (emails, IPs) does on a match
    style: str = "label"  # how a masked value looks
    keep: int = 3  # characters the keep-ends style leaves at each end
    allow: tuple[str, ...] = ()  # path or path#rule entries that accept a false positive

    @classmethod
    def load(cls, raw: Meta) -> Self:
        raw = _with_current_keys(raw)
        return cls(
            packs=current_packs(_items(raw, "masking.packs", cls.packs)),
            errors=_text(raw, "masking.errors", cls.errors),
            warnings=_text(raw, "masking.warnings", cls.warnings),
            style=_text(raw, "masking.style", cls.style),
            keep=_whole(raw, "masking.keep", cls.keep),
            allow=tuple(as_list(raw.get("masking.allow"))),
        )

    def __post_init__(self) -> None:
        _check_choice("masking.errors", self.errors, ACTIONS)
        _check_choice("masking.warnings", self.warnings, ACTIONS)
        _check_choice("masking.style", self.style, MASK_STYLES)


def _check_choice(key: str, value: str, choices: tuple[str, ...]) -> None:
    if value not in choices:
        msg = f"keel.yaml {key} must be one of {', '.join(choices)}"
        raise KeelError(msg)


def _api_version(raw: Meta) -> int:
    """Read apiVersion, such as keel/v1. A keel 0.0.x keel.yaml has format: 1 instead."""
    if "apiVersion" not in raw:
        return _whole(raw, "format", API_VERSION)
    found = re.fullmatch(r"keel/v(\d+)", _text(raw, "apiVersion", ""))
    if not found:
        msg = "keel.yaml apiVersion must look like keel/v1"
        raise KeelError(msg)
    return int(found.group(1))


@dataclass(frozen=True)
class Config:
    name: str
    kb_root: str
    mode: str
    domains: tuple[str, ...]
    review_months: int
    api_version: int
    max_classification: str
    agents: tuple[str, ...] = AGENTS
    publish: str = "pr"
    repos: tuple[str, ...] = ()
    search: SearchSettings = SearchSettings()
    masking: MaskingSettings = MaskingSettings()
    legacy: tuple[str, ...] = ()  # keys of keel 0.0.x still in keel.yaml

    @classmethod
    def load(cls, path: Path) -> Self:
        """Read keel.yaml, which uses the same YAML subset as doc frontmatter."""
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        raw = parse_frontmatter(f"---\n{text}\n---")[0]
        return cls(
            name=_text(raw, "name", "Knowledge base"),
            kb_root=_text(raw, "kb_root", "."),
            mode=_text(raw, "mode", "git"),
            domains=tuple(as_list(raw.get("domains"))),
            review_months=_whole(raw, "review_months", _DEFAULT_REVIEW_MONTHS, 1),
            api_version=_api_version(raw),
            max_classification=_text(raw, "max_classification", "confidential"),
            agents=_items(raw, "agents", AGENTS),
            publish=_text(raw, "publish", "pr"),
            repos=tuple(as_list(raw.get("repos"))),
            search=SearchSettings.load(raw),
            masking=MaskingSettings.load(raw),
            legacy=tuple(legacy_keys(raw)),
        )

    def __post_init__(self) -> None:
        """Refuse a value keel cannot act on, naming its keel.yaml key."""
        if self.mode not in MODES:
            msg = f"keel.yaml mode must be git or local, got '{self.mode}'"
            raise KeelError(msg)
        check_agents(self.agents, "keel.yaml agents")
        _check_choice("max_classification", self.max_classification, CLASSIFICATIONS)
        _check_choice("publish", self.publish, PUBLISH)
        if self.api_version > API_VERSION:
            msg = f"this KB uses apiVersion keel/v{self.api_version}, "
            msg += f"keel reads up to keel/v{API_VERSION}. Run: uv tool upgrade keel-kb"
            raise KeelError(msg)


@dataclass(frozen=True)
class Doc:
    path: Path
    meta: Meta
    body: str
    text: str
    offset: int

    @classmethod
    def load(cls, path: Path) -> Self:
        # utf-8-sig drops a leading byte order mark, which would hide the frontmatter.
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        meta, body, offset = parse_frontmatter(text)
        return cls(path, meta, body, text, offset)

    @property
    def id(self) -> str:
        return self.field("id")

    @property
    def type(self) -> str:
        return self.field("type")

    @property
    def status(self) -> str:
        return self.field("status")

    @cached_property
    def prose(self) -> str:
        """The body without code, where links and footnotes are only examples."""
        lines = (line for _, line in unfenced_lines(self.body.splitlines()))
        return _INLINE_CODE.sub("", "\n".join(lines))

    def field(self, key: str, default: str = "") -> str:
        """One frontmatter value as text, a list reads as its comma-joined items."""
        value = self.meta.get(key)
        if value is None:
            return default
        return ", ".join(value) if isinstance(value, list) else value

    def items(self, key: str) -> list[str]:
        return as_list(self.meta.get(key))


@dataclass(frozen=True)
class GlossaryRow:
    term: str
    aliases: tuple[str, ...]
    meaning: str

    @property
    def names(self) -> list[str]:
        return [self.term, *self.aliases]


def _glossary_row(line: str) -> GlossaryRow | None:
    """Parse one table row; the header, the rule under it, and other lines give None."""
    if not line.startswith("|") or _GLOSSARY_RULE.match(line):
        return None
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) < _GLOSSARY_CELLS or cells[0].lower() == "term":
        return None
    aliases = tuple(a.strip() for a in cells[1].split(",") if a.strip())
    return GlossaryRow(cells[0], aliases, cells[2])


def find_home(start: Path) -> Path:
    """Return the nearest folder at or above start with keel.yaml, else the one KB just below it."""
    start = start.resolve()
    for folder in (start, *start.parents):
        if (folder / CONFIG).is_file():
            return folder
    # A workspace holds the KB one level down, next to the code repositories.
    below = sorted(p.parent for p in start.glob(f"*/{CONFIG}"))
    if len(below) == 1:
        return below[0]
    if below:
        names = ", ".join(p.name for p in below)
        msg = f"{start} holds several KBs ({names}). Pass -C <folder>"
        raise KeelError(msg)
    msg = f"no {CONFIG} in {start} or above. Run `keel init <folder>`, or pass -C <folder>"
    raise KeelError(msg)


@dataclass(frozen=True)
class Kb:
    home: Path
    config: Config

    @classmethod
    def load(cls, start: Path | None = None) -> Self:
        home = find_home(start or Path.cwd())
        return cls(home, Config.load(home / CONFIG))

    @cached_property
    def root(self) -> Path:
        return (self.home / self.config.kb_root).resolve()

    @property
    def kb(self) -> Path:
        return self.root / "kb"

    @property
    def raw(self) -> Path:
        return self.root / "raw"

    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def index_dir(self) -> Path:
        return self.root / ".index"

    @property
    def inbox(self) -> Path:
        return self.root / "inbox"

    @property
    def evals(self) -> Path:
        return self.root / "evals" / "golden.jsonl"

    @property
    def manifest(self) -> Path:
        return self.raw / "MANIFEST.csv"

    @property
    def db_path(self) -> Path:
        return self.data / "kb.duckdb"

    def pii_scan(self, text: str, *rels: str) -> list[Finding]:
        """Scan text for sensitive data, minus what masking.allow accepts for any of these paths."""

        def allowed(label: str) -> bool:
            for entry in self.config.masking.allow:
                path, _, accepted = entry.partition("#")
                if path.strip() in rels and accepted.strip() in {"", label}:
                    return True
            return False

        return [f for f in self.pii.scan(text) if not allowed(f.label)]

    def pii_mask(self, text: str, *rels: str) -> str:
        """Mask what pii_scan finds with action mask, so masking.allow holds here too."""
        found = self.pii_scan(text, *rels)
        return self.pii.mask(text, {f.label for f in found if f.action == "mask"})

    @property
    def glossary_path(self) -> Path:
        return self.kb / "glossary.md"

    def template(self, kind: str) -> Path | None:
        """Return templates/<kind>.md from the KB folder, else from keel."""
        found = (d / f"{kind}.md" for d in (self.home / "templates", PACKAGE / "templates"))
        return next((p for p in found if p.is_file()), None)

    def template_kinds(self) -> list[str]:
        folders = (self.home / "templates", PACKAGE / "templates")
        return sorted({p.stem for d in folders if d.is_dir() for p in d.glob("*.md")})

    @cached_property
    def pii(self) -> PiiScanner:
        settings = self.config.masking
        actions: dict[Level, str] = {"error": settings.errors, "warn": settings.warnings}
        # masking/ holds a team's own packs; pii/ is where keel 0.0.x kept them.
        folders = (self.home / "masking", self.home / "pii", PACKAGE / "pii")
        return load_pii(folders, settings.packs, actions, Masking(settings.style, settings.keep))

    def rel(self, path: Path) -> str:
        """Path relative to kb_root, as stored in indexes and the manifest."""
        try:
            return str(path.resolve().relative_to(self.root))
        except ValueError:
            return str(path)

    def show(self, path: Path) -> str:
        """Path relative to the folder of keel.yaml, so links open from the KB folder."""
        try:
            return str(path.resolve().relative_to(self.home))
        except ValueError:
            return str(path)

    def local_source(self, source: str) -> Path | None:
        """Resolve a relative source inside kb_root; absolute, home, or escaping paths give None."""
        if source.startswith(("/", "~", "\\")) or _DRIVE_PATH.match(source):
            return None
        path = (self.root / source).resolve()
        return path if path.is_relative_to(self.root) else None

    def review_by(self, start: dt.date | None = None) -> dt.date:
        """Start plus review_months, clamped to day 28 so every month is valid."""
        day = start or today()
        months = day.month - 1 + self.config.review_months
        return dt.date(day.year + months // 12, months % 12 + 1, min(day.day, _LAST_SAFE_DAY))

    def doc_paths(self, *, include_archive: bool = False) -> Iterator[Path]:
        if not self.kb.exists():
            return
        for path in sorted(self.kb.rglob("*.md")):
            archived = "archive" in path.relative_to(self.kb).parts
            if not is_skipped(path.name) and (include_archive or not archived):
                yield path

    def search_paths(self) -> list[Path]:
        """Doc paths that search covers: every doc outside archive/ except the glossary."""
        return [p for p in self.doc_paths() if p != self.glossary_path]

    def docs(self, *, include_archive: bool = False) -> list[Doc]:
        return [Doc.load(p) for p in self.doc_paths(include_archive=include_archive)]

    def by_id(self) -> dict[str, Doc]:
        return {d.id: d for d in self.docs(include_archive=True) if d.id}

    def glossary(self) -> list[GlossaryRow]:
        """Rows of the kb/glossary.md table: | Term | Aliases (comma separated) | Meaning |."""
        if not self.glossary_path.exists():
            return []
        lines = self.glossary_path.read_text(encoding="utf-8", errors="replace").splitlines()
        return [row for row in map(_glossary_row, lines) if row]

    def resolve(self, ref: str) -> Path | None:
        """Find a doc by id or by a path inside kb_root; paths outside it are refused."""
        path = (self.root / ref).resolve()
        if path.is_file() and path.is_relative_to(self.root):
            return path
        cached = self._cached_id(ref)
        if cached:
            return cached
        doc = self.by_id().get(ref)
        return doc.path if doc else None

    def _cached_id(self, ref: str) -> Path | None:
        ids = self.index_dir / "ids.json"
        try:
            hit = json.loads(ids.read_text(encoding="utf-8")).get(ref)
        except (OSError, ValueError):
            return None
        return self.root / hit if hit and (self.root / hit).is_file() else None
