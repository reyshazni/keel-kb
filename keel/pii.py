"""PII and credential rules from pii/<name>.json packs: each blocks, masks, warns, or is off."""

import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

from keel.errors import KeelError

Level = Literal["error", "warn"]
ACTIONS = ("block", "mask", "warn", "off")
MASK_STYLES = ("label", "stars", "keep-ends", "redact")
_LUHN_DOUBLE_OVER = 9


# Where every message about a found secret sends the user.
KEYCHAIN_HINT = "Store it in your keychain: keel hints secrets"


def luhn(digits: str) -> bool:
    total = 0
    for i, digit in enumerate(reversed(digits)):
        value = int(digit) * (2 if i % 2 else 1)
        total += value - _LUHN_DOUBLE_OVER if value > _LUHN_DOUBLE_OVER else value
    return total % 10 == 0


@dataclass(frozen=True)
class Masking:
    style: str = "label"
    keep: int = 3

    def apply(self, label: str, value: str) -> str:
        """Return the replacement for one match, for example 411*************111 for keep-ends."""
        if self.style == "stars":
            return "*" * len(value)
        if self.style == "keep-ends":
            hidden = len(value) - 2 * self.keep
            if hidden <= 0:
                return "*" * len(value)
            return value[: self.keep] + "*" * hidden + value[len(value) - self.keep :]
        if self.style == "redact":
            return "[REDACTED]"
        return f"[masked {label}]"


@dataclass(frozen=True)
class PiiRule:
    label: str
    pattern: re.Pattern[str]
    check: str | None
    level: Level
    action: str
    secret: bool = False

    def hits(self, text: str) -> list[re.Match[str]]:
        found = list(self.pattern.finditer(text))
        if self.check == "luhn":
            found = [m for m in found if luhn(re.sub(r"\D", "", m.group(0)))]
        return found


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
                lines = tuple(sorted({text.count("\n", 0, m.start()) + 1 for m in hits}))
                findings.append(Finding(rule.label, rule.level, rule.action, lines, rule.secret))
        return findings

    def mask(self, text: str, rules: set[str] | None = None) -> str:
        """Mask matches of rules whose action is mask, or of the named rules."""
        for rule in self.rules:
            wanted = rule.label in rules if rules is not None else rule.action == "mask"
            if not wanted or rule.action == "off":
                continue
            for match in reversed(rule.hits(text)):
                masked = self.masking.apply(rule.label, match.group(0))
                text = text[: match.start()] + masked + text[match.end() :]
        return text


def _rule(entry: list[str | None], level: Level, default: str) -> PiiRule:
    """Read [label, regex, check?, action?]; check is "luhn" or null, action overrides the level."""
    label, pattern, check, action = [*entry, None, None][:4]
    if action is not None and action not in ACTIONS:
        msg = f"pii rule '{label}': action must be one of {', '.join(ACTIONS)}"
        raise KeelError(msg)
    return PiiRule(str(label), re.compile(str(pattern)), check, level, action or default)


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
        path = next((f / f"{name}.json" for f in folders if (f / f"{name}.json").is_file()), None)
        if path is None:
            names = {p.stem for f in folders if f.is_dir() for p in f.glob("*.json")}
            have = ", ".join(sorted(names))
            msg = f"keel.yaml pii_packs: no pack '{name}' (have: {have})"
            raise KeelError(msg)
        pack = json.loads(path.read_text(encoding="utf-8"))
        rules += [_rule(e, "error", actions["error"]) for e in pack.get("errors", [])]
        rules += [_rule(e, "warn", actions["warn"]) for e in pack.get("warnings", [])]
        secrets = set(pack.get("secrets", []))
        rules = [replace(r, secret=True) if r.label in secrets else r for r in rules]
    return PiiScanner(tuple(rules), masking or Masking())
