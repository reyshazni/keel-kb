"""Tokens, term patterns, and slugs shared by search, the graph, and the benchmark."""

import re
import unicodedata
from functools import lru_cache

# To add a language, add a line here (https://reyshazni.github.io/keel-kb/guides/customize/).
STOPWORDS_BY_LANG: dict[str, frozenset[str]] = {
    "en": frozenset(
        (
            "a an the of to in on for and or is are be with how what when who which do does can "
            "i we our my at by from as it this that"
        ).split()
    ),
    "es": frozenset(
        (
            "el la los las un una de del al y o en con por para que qué como cómo cuando cuándo "
            "quien quién es son se lo su sus mi"
        ).split()
    ),
    "id": frozenset(
        (
            "yang dan di ke dari untuk dengan atau ini itu apa bagaimana kapan siapa adalah ada "
            "pada tidak kalau jika gimana gak ga nya"
        ).split()
    ),
}

_CJK_RANGES = "\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
CJK = re.compile(f"[{_CJK_RANGES}]+")
_CJK_SPLIT = re.compile(f"([{_CJK_RANGES}]+)")
_HIRAGANA = re.compile("^[\u3040-\u309f]+$")
_CJK_FUNCTION_CHARS = frozenset("的是在了吗呢么什哪里个这那有和与也就都")
_WORD = re.compile(r"[\w/.-]+")
# A combining mark on a Latin letter (U+0000 to U+024F). Marks on kana and other scripts stay.
_LATIN_MARK = re.compile(
    r"([\x00-\u024f])[\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]+"
)
_BIGRAM = 2
_SLUG_CHARS = 60
_NON_SLUG = re.compile(r"[^a-zA-Z0-9]+")
# Search and graph build the same few patterns for every doc, so compile each once.
_PATTERN_CACHE = 1024


def is_cjk(text: str) -> bool:
    return CJK.search(text) is not None


def cjk_bigrams(run: str) -> list[str]:
    """Split a CJK run into overlapping 2-character pieces, minus hiragana and function pieces."""
    grams = [run] if len(run) < _BIGRAM else [run[i : i + _BIGRAM] for i in range(len(run) - 1)]
    return [g for g in grams if not _HIRAGANA.match(g) and not set(g) <= _CJK_FUNCTION_CHARS]


def fold(text: str) -> str:
    """Lowercase text and drop accents from Latin letters, so garantía matches garantia."""
    text = text.lower()
    if text.isascii():
        return text
    return unicodedata.normalize("NFC", _LATIN_MARK.sub(r"\1", unicodedata.normalize("NFKD", text)))


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for word in _WORD.findall(fold(text)):
        if not is_cjk(word):
            tokens.append(word)
            continue
        for part in _CJK_SPLIT.split(word):
            if CJK.fullmatch(part):
                tokens += cjk_bigrams(part)
            elif part:
                tokens.append(part)
    return tokens


@lru_cache(maxsize=_PATTERN_CACHE)
def term_pattern(term: str) -> re.Pattern[str]:
    """CJK pieces match anywhere, other terms must start at a word boundary."""
    return re.compile(re.escape(term) if is_cjk(term) else rf"(?<!\w){re.escape(term)}")


@lru_cache(maxsize=_PATTERN_CACHE)
def word_pattern(word: str, flags: int = 0) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", flags)


_FENCE = re.compile(r"^ {0,3}(```|~~~)")


def conflict_marker_lines(text: str) -> list[int]:
    """Line numbers of git conflict markers outside fenced code blocks."""
    found, fence = [], None
    for number, line in enumerate(text.splitlines(), 1):
        if match := _FENCE.match(line):
            fence = None if fence == match[1] else fence or match[1]
        elif fence is None and (line.startswith(("<<<<<<< ", ">>>>>>> ")) or line == "======="):
            found.append(number)
    return found


def slugify(text: str) -> str:
    slug = _NON_SLUG.sub("-", text.lower()).strip("-")
    return slug[:_SLUG_CHARS] or "untitled"


def plural(count: int, word: str) -> str:
    """Return "1 file" or "2 files"; every word keel counts takes a plain s."""
    return f"{count} {word}" if count == 1 else f"{count} {word}s"
