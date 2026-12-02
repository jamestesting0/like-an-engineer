"""IDs (model.md §3): feature keys with numbers, and date-plus-random IDs for things written in parallel."""

from __future__ import annotations

import re
import secrets
from datetime import datetime

CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
DATED_PREFIXES = ("DEC", "LOG", "SRC", "EV", "STU", "IN", "REP", "PB", "ST")
DATED = re.compile(r"^(DEC|LOG|SRC|EV|STU|IN|REP|PB|ST)-\d{6}-[0-9A-HJKMNP-TV-Z]{4}$")
KEYED = re.compile(r"^([A-Z]{2,4})-([QSG]?)(\d+)$")
KEY = re.compile(r"^[A-Z]{2,4}$")


def dated(prefix: str, when: datetime | None = None) -> str:
    assert prefix in DATED_PREFIXES, prefix
    when = when or datetime.now().astimezone()
    suffix = "".join(secrets.choice(CROCKFORD) for _ in range(4))
    return f"{prefix}-{when:%y%m%d}-{suffix}"


def split_keyed(item_id: str) -> tuple[str, str, int] | None:
    """BK-4 -> ("BK", "", 4); BK-Q1 -> ("BK", "Q", 1)."""
    m = KEYED.match(item_id)
    return (m.group(1), m.group(2), int(m.group(3))) if m else None


def slugify(text: str, fallback: str = "item") -> str:
    import unicodedata
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug[:60].strip("-") or fallback


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def parse_time(value: str) -> datetime:
    """Record times are ISO 8601 with an offset; a bare date or naive time is read as local time."""
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.astimezone()
