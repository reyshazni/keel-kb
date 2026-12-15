"""keel migrate: rewrite a keel.yaml and KB folder from keel 0.0.x to the current keys."""

import re

from keel.frontmatter import parse_frontmatter
from keel.kb import CONFIG, Kb, MaskingSettings, legacy_keys

# Comment lines keel 0.0.x wrote above the keys this migration removes.
_OLD_COMMENT = re.compile(
    r"^# (Packs from keel|What a match does|How mask looks|KB format version)"
)
_API_VERSION = (
    "# Layout of this KB. keel refuses a newer one and tells you to upgrade. Do not edit.",
    "apiVersion: keel/v{n}",
)
_TOP_KEY = re.compile(r"^([A-Za-z_][\w-]*):")


def masking_block(settings: MaskingSettings) -> str:
    """Return the masking: block of keel.yaml for these settings, with its comments."""

    def items(values: tuple[str, ...]) -> str:
        return f"[{', '.join(values)}]"

    return (
        "# Data masking: secrets, payment data, contact details, infra details, and national IDs.\n"
        "masking:\n"
        "  # Packs: secrets, payment (cards, IBAN), contact (email, phone), infra (IPs, paths),\n"
        "  # indonesia (NIK, NPWP). Your own packs go in masking/<name>.json.\n"
        f"  packs: {items(settings.packs)}\n"
        "  # What a match does: block, mask, warn, or off. Packs set their errors and warnings.\n"
        f"  errors: {settings.errors}\n"
        f"  warnings: {settings.warnings}\n"
        "  # How a masked value looks: label, stars, keep-ends (keeps `keep` characters), redact.\n"
        f"  style: {settings.style}\n"
        f"  keep: {settings.keep}\n"
        "  # A false positive to accept: path, or path#rule, relative to keel.yaml.\n"
        f"  allow: {items(settings.allow)}\n"
    )


def migrate(kb: Kb) -> list[str]:
    """Rewrite keel.yaml with the current keys and move pii/ to masking/; return what changed."""
    changes = _migrate_config(kb)
    old, new = kb.home / "pii", kb.home / "masking"
    if old.is_dir() and not new.exists():
        old.rename(new)
        changes.append("moved pii/ to masking/")
    return changes


def _migrate_config(kb: Kb) -> list[str]:
    path = kb.home / CONFIG
    text = path.read_text(encoding="utf-8")
    raw = parse_frontmatter(f"---\n{text}\n---")[0]
    old = legacy_keys(raw)
    if not old:
        return []
    kept = [line for line in text.splitlines() if not _removed(line, old)]
    if "format" in old:
        at = 1 if kept and kept[0].startswith("#") else 0
        kept[at:at] = [line.format(n=kb.config.api_version) for line in _API_VERSION]
    block = "" if "masking" in raw else masking_block(MaskingSettings.load(raw))
    path.write_text("\n".join(kept).rstrip("\n") + "\n" + block, encoding="utf-8")
    return [f"keel.yaml: replaced {', '.join(old)}" + (" with a masking: block" if block else "")]


def _removed(line: str, old: list[str]) -> bool:
    key = _TOP_KEY.match(line)
    return bool(key and key.group(1) in old) or bool(_OLD_COMMENT.match(line))
