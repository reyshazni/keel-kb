"""PII and credential checks from pii/<name>.json packs, with an optional Luhn checksum."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from keel.errors import KeelError

Level = Literal["error", "warn"]
_LUHN_DOUBLE_OVER = 9


def luhn(digits: str) -> bool:
    total = 0
    for i, digit in enumerate(reversed(digits)):
        value = int(digit) * (2 if i % 2 else 1)
        total += value - _LUHN_DOUBLE_OVER if value > _LUHN_DOUBLE_OVER else value
    return total % 10 == 0


@dataclass(frozen=True)
class PiiRule:
    label: str
    pattern: re.Pattern[str]
    check: str | None

    def matches(self, text: str) -> bool:
        if self.check != "luhn":
            return self.pattern.search(text) is not None
        return any(luhn(re.sub(r"\D", "", m.group(0))) for m in self.pattern.finditer(text))


@dataclass(frozen=True)
class PiiScanner:
    errors: tuple[PiiRule, ...]
    warnings: tuple[PiiRule, ...]

    def scan(self, text: str) -> list[tuple[Level, str]]:
        """(level, label) for each rule that matches the text at least once."""
        levels: tuple[tuple[Level, tuple[PiiRule, ...]], ...] = (
            ("error", self.errors),
            ("warn", self.warnings),
        )
        return [(level, r.label) for level, rules in levels for r in rules if r.matches(text)]


def _rule(entry: list[str]) -> PiiRule:
    label, pattern, *check = entry
    return PiiRule(label, re.compile(pattern), check[0] if check else None)


def load_pii(pii_dir: Path, packs: tuple[str, ...]) -> PiiScanner:
    """Each pack is {"errors": [[label, regex, check?], ...], "warnings": [...]}."""
    errors: list[PiiRule] = []
    warnings: list[PiiRule] = []
    for name in packs:
        path = pii_dir / f"{name}.json"
        if not path.exists():
            have = ", ".join(sorted(p.stem for p in pii_dir.glob("*.json")))
            msg = f"keel.yaml pii_packs: no pack '{name}' (have: {have})"
            raise KeelError(msg)
        pack = json.loads(path.read_text(encoding="utf-8"))
        errors += map(_rule, pack.get("errors", []))
        warnings += map(_rule, pack.get("warnings", []))
    return PiiScanner(tuple(errors), tuple(warnings))
