"""PII and credential rules from pii/<name>.json packs: each blocks, masks, warns, or is off."""

import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from keel.errors import KeelError

if TYPE_CHECKING:
    from collections.abc import Callable

Level = Literal["error", "warn"]
ACTIONS = ("block", "mask", "warn", "off")
MASK_STYLES = ("label", "stars", "keep-ends", "redact")
CHECKS = ("luhn", "iban", "nik")
_LUHN_DOUBLE_OVER = 9
_IBAN_MOVED = 4
_RULE_FIELDS = (2, 4)
_SPACE = re.compile(r"\s")
_NON_DIGIT = re.compile(r"\D")


# Where every message about a found secret sends the user.
KEYCHAIN_HINT = "Store it in your keychain: keel hints secrets"


def luhn(digits: str) -> bool:
    total = 0
    for i, digit in enumerate(reversed(digits)):
        value = int(digit) * (2 if i % 2 else 1)
        total += value - _LUHN_DOUBLE_OVER if value > _LUHN_DOUBLE_OVER else value
    return total % 10 == 0


def iban(text: str) -> bool:
    """Tell a real IBAN by its mod-97 checksum, so product codes and hashes do not match."""
    code = _SPACE.sub("", text).upper()
    if not (code.isascii() and code.isalnum()):
        return False
    moved = code[_IBAN_MOVED:] + code[:_IBAN_MOVED]
    return int("".join(str(int(c, 36)) for c in moved)) % 97 == 1


# Indonesian province codes, the first 2 digits of a NIK (Kemendagri).
_PROVINCES = frozenset(
    "11 12 13 14 15 16 17 18 19 21 31 32 33 34 35 36 51 52 53 61 62 63 64 65 "
    "71 72 73 74 75 76 81 82 91 92 93 94 95 96 97".split()
)
_WOMAN_DAY = 40  # a NIK adds 40 to the birth day of a woman


def nik(digits: str) -> bool:
    """Tell a real NIK by its layout: province, district, birth day and month, then a serial."""
    day, month = int(digits[6:8]), int(digits[8:10])
    day -= _WOMAN_DAY if day > _WOMAN_DAY else 0
    real_day, real_month = 1 <= day <= 31, 1 <= month <= 12  # noqa: PLR2004
    return digits[:2] in _PROVINCES and real_day and real_month and digits[12:] != "0000"


# The checksum each check name runs on a match, so a random number does not count as a hit.
_VALID: dict[str, "Callable[[str], bool]"] = {
    "luhn": lambda value: luhn(_NON_DIGIT.sub("", value)),
    "iban": iban,
    "nik": lambda value: nik(_NON_DIGIT.sub("", value)),
}


@dataclass(frozen=True)
class Masking:
    style: str = "label"
    keep: int = 3

    def apply(self, label: str, value: str) -> str:
        """Return the replacement for one match, for example 411*************111 for keep-ends."""
        if self.style == "keep-ends":
            return self._keep_ends(value)
        fixed = {"stars": "*" * len(value), "redact": "[REDACTED]"}
        return fixed.get(self.style, f"[masked {label}]")

    def _keep_ends(self, value: str) -> str:
        hidden = len(value) - 2 * self.keep
        if hidden <= 0:
            return "*" * len(value)
        return value[: self.keep] + "*" * hidden + value[len(value) - self.keep :]


@dataclass(frozen=True)
class PiiRule:
    label: str
    pattern: re.Pattern[str]
    check: str | None
    level: Level
    action: str
    secret: bool = False

    def hits(self, text: str) -> list[re.Match[str]]:
        valid = _VALID.get(self.check or "")
        found = self.pattern.finditer(text)
        return [m for m in found if valid(m.group(0))] if valid else list(found)


@dataclass(frozen=True)
class Finding:
    label: str
    level: Level
    action: str
    lines: tuple[int, ...] = field(default=(), compare=False)
    secret: bool = field(default=False, compare=False)


@dataclass(frozen=True)
class PiiScanner:
    rules: tuple[PiiRule, ...]
    masking: Masking = Masking()

    @property
    def errors(self) -> tuple[PiiRule, ...]:
        return tuple(r for r in self.rules if r.level == "error")

    def scan(self, text: str) -> list[Finding]:
        """Return one finding per rule that matches; rules switched off never match."""
        findings = []
        for rule in self.rules:
            hits = rule.hits(text) if rule.action != "off" else []
            if hits:
                lines, line, last = set(), 1, 0
                for m in hits:  # hits come in order, so count each newline once
                    line, last = line + text.count("\n", last, m.start()), m.start()
                    lines.add(line)
                found = Finding(
                    rule.label, rule.level, rule.action, tuple(sorted(lines)), rule.secret
                )
                findings.append(found)
        return findings

    def mask(self, text: str, rules: set[str] | None = None) -> str:
        """Mask matches of rules whose action is mask, or of the named rules."""
        for rule in self.rules:
            wanted = rule.label in rules if rules is not None else rule.action == "mask"
            if not wanted or rule.action == "off":
                continue
            parts, last = [], 0
            for match in rule.hits(text):
                masked = self.masking.apply(rule.label, match.group(0))
                parts += [text[last : match.start()], masked]
                last = match.end()
            text = "".join([*parts, text[last:]])
        return text


def _rule(entry: object, level: Level, default: str, where: str) -> PiiRule:
    """Read [label, regex, check?, action?]: check is luhn, iban, or null. Action beats level."""
    if not isinstance(entry, list) or not _RULE_FIELDS[0] <= len(entry) <= _RULE_FIELDS[1]:
        msg = f"{where}: each rule must be [label, regex, check?, action?], got {entry!r}"
        raise KeelError(msg)
    label, pattern, check, action = [*entry, None, None][:4]
    if check is not None and check not in CHECKS:
        msg = f"{where}: rule '{label}': check must be {' or '.join(CHECKS)} or null"
        raise KeelError(msg)
    if action is not None and action not in ACTIONS:
        msg = f"{where}: rule '{label}': action must be one of {', '.join(ACTIONS)}"
        raise KeelError(msg)
    compiled = _compile(str(pattern), f"{where}: rule '{label}'")
    return PiiRule(str(label), compiled, check, level, action or default)


def _compile(pattern: str, where: str) -> re.Pattern[str]:
    try:
        return re.compile(pattern)
    except re.error as e:
        msg = f"{where}: invalid regex: {e}"
        raise KeelError(msg) from e


def _read_pack(path: Path) -> dict[str, list[object]]:
    """Read one pack file, or say which file is wrong and how."""
    try:
        pack = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        msg = f"pii pack {path}: invalid JSON: {e}"
        raise KeelError(msg) from e
    if not isinstance(pack, dict):
        msg = f'pii pack {path}: must be a JSON object with "errors" and "warnings" lists'
        raise KeelError(msg)
    for key in ("errors", "warnings", "secrets"):
        if not isinstance(pack.get(key, []), list):
            msg = f'pii pack {path}: "{key}" must be a list'
            raise KeelError(msg)
    return pack


def _pack_path(folders: tuple[Path, ...], name: str) -> Path:
    """Return <name>.json from the first folder that holds it, or list the packs there are."""
    path = next((f / f"{name}.json" for f in folders if (f / f"{name}.json").is_file()), None)
    if path is None:
        names = {p.stem for f in folders if f.is_dir() for p in f.glob("*.json")}
        msg = f"keel.yaml masking.packs: no pack '{name}' (have: {', '.join(sorted(names))})"
        raise KeelError(msg)
    return path


def load_pii(
    folders: tuple[Path, ...],
    packs: tuple[str, ...],
    actions: dict[Level, str] | None = None,
    masking: Masking | None = None,
) -> PiiScanner:
    """Load each pack from the first folder that holds <name>.json."""
    actions = actions or {"error": "block", "warn": "warn"}
    rules: list[PiiRule] = []
    for name in packs:
        path = _pack_path(folders, name)
        pack, where = _read_pack(path), f"pii pack {path}"
        rules += [_rule(e, "error", actions["error"], where) for e in pack.get("errors", [])]
        rules += [_rule(e, "warn", actions["warn"], where) for e in pack.get("warnings", [])]
        secrets = set(pack.get("secrets", []))
        rules = [replace(r, secret=True) if r.label in secrets else r for r in rules]
    return PiiScanner(tuple(rules), masking or Masking())
