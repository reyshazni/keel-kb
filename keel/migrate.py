"""keel migrate: rewrite a keel.yaml and KB folder from keel 0.0.x to the current keys."""

import re

from keel.errors import KeelError
from keel.frontmatter import Meta, inline_list, parse_frontmatter
from keel.kb import CONFIG, LEGACY_KEYS, Kb, MaskingSettings, legacy_keys

# Comment lines keel 0.0.x wrote above the keys this migration removes.
_OLD_COMMENT = re.compile(
    r"^# (Packs from keel|What a match does|How mask looks|KB format version)"
)
_API_VERSION = (
    "# Layout of this KB. keel refuses a newer one and tells you to upgrade. Do not edit.",
    "apiVersion: keel/v{n}",
)
_TOP_KEY = re.compile(r"^([A-Za-z_][\w-]*):")
_NESTED = re.compile(r"^(\s+[^\s#]|-)")


def masking_block(settings: MaskingSettings) -> str:
    """Return the masking: block of keel.yaml for these settings, with its comments."""
    return (
        "# Data masking: secrets, payment data, contact details, infra details, and national IDs.\n"
        "masking:\n"
        "  # Packs: secrets, payment (cards, IBAN), contact (email, phone), infra (IPs, paths),\n"
        "  # indonesia (NIK, NPWP). Your own packs go in masking/<name>.json.\n"
        f"  packs: {inline_list(settings.packs)}\n"
        "  # What a match does: block, mask, warn, or off. Packs set their errors and warnings.\n"
        f"  errors: {settings.errors}\n"
        f"  warnings: {settings.warnings}\n"
        "  # How a masked value looks: label, stars, keep-ends (keeps `keep` characters), redact.\n"
        f"  style: {settings.style}\n"
        f"  keep: {settings.keep}\n"
        "  # A false positive to accept: path, or path#rule, relative to keel.yaml.\n"
        f"  allow: {inline_list(settings.allow)}\n"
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
    if "masking" in raw:
        _refuse_unmoved(raw)
    kept = _without_keys(text, old)
    if "format" in old:
        at = 1 if kept and kept[0].startswith("#") else 0
        kept[at:at] = [line.format(n=kb.config.api_version) for line in _API_VERSION]
    block = "" if "masking" in raw else masking_block(MaskingSettings.load(raw))
    path.write_text("\n".join(kept).rstrip("\n") + "\n" + block, encoding="utf-8")
    return [f"keel.yaml: replaced {', '.join(old)}" + (" with a masking: block" if block else "")]


def _refuse_unmoved(raw: Meta) -> None:
    """Refuse when the user's masking: block lacks an old key, which would drop its value."""
    unmoved = [
        f"{old} to {new}" for old, new in LEGACY_KEYS.items() if old in raw and new not in raw
    ]
    if unmoved:
        msg = (
            "keel.yaml has a masking: block and older keys that it does not set. "
            f"Move these by hand, then run again: {', '.join(unmoved)}"
        )
        raise KeelError(msg)


def _without_keys(text: str, old: list[str]) -> list[str]:
    """Return the lines without the old keys, the lines nested under them, and their comments."""
    kept, removing = [], False
    for line in text.splitlines():
        nested = _NESTED.match(line) is not None
        comment = line.lstrip().startswith("#")
        if line.strip() and not nested and not comment:
            key = _TOP_KEY.match(line)
            removing = key is not None and key.group(1) in old
        belongs = removing and line.strip() and not comment
        if not belongs and not _OLD_COMMENT.match(line):
            kept.append(line)
    return kept
