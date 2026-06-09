"""Shared building blocks for all job providers.

Every provider returns a list of normalized ``Job`` objects so the frontend can
treat all sources uniformly. ``BaseProvider`` defines the contract; concrete
providers live in sibling modules and register themselves in ``__init__.py``.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

import requests

# A realistic browser User-Agent. Several of the unofficial endpoints (Amazon,
# Uber, Microsoft) return empty or 403 responses to obvious bot agents.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

DEFAULT_TIMEOUT = 20  # seconds, per HTTP request


class ProviderNotConfigured(Exception):
    """Raised by pluggable providers whose public endpoint hasn't been captured yet.

    The dispatcher turns this into a friendly per-source status instead of an error.
    """


def make_session() -> requests.Session:
    """A requests Session preconfigured with a browser-like User-Agent."""
    s = requests.Session()
    s.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
        }
    )
    return s


# Module-level session shared across providers (connection pooling).
SESSION = make_session()


@dataclass
class Job:
    """A single normalized job posting."""

    source: str
    title: str
    company: str
    location: str = ""
    level: str = ""           # classified seniority: entry/mid/senior/staff/""
    date_posted: str = ""     # ISO-8601 date string, or "" if unknown
    url: str = ""
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    description: str = ""      # short snippet, not the full text

    def to_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Date helpers
# --------------------------------------------------------------------------- #

def parse_date(value) -> Optional[datetime]:
    """Best-effort parse of the many date formats career sites emit.

    Returns a timezone-aware UTC datetime, or ``None`` if unparseable.
    """
    if value is None or value == "":
        return None

    # Already a datetime/date?
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

    # Epoch milliseconds or seconds (TurboHire/MyNextHire style).
    if isinstance(value, (int, float)):
        ts = float(value)
        if ts > 1e12:  # milliseconds
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None

    text = str(value).strip()
    if not text:
        return None

    # Numeric string epoch.
    if re.fullmatch(r"\d{10,13}", text):
        return parse_date(int(text))

    # ISO-8601, handling a trailing Z.
    iso = text.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(iso)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass

    # Common explicit formats.
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d-%m-%Y", "%b %d, %Y", "%d %b %Y"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def to_iso_date(value) -> str:
    """Normalize any supported date input to a ``YYYY-MM-DD`` string ("" if unknown)."""
    dt = parse_date(value)
    return dt.date().isoformat() if dt else ""


def within_age(value, max_age_hours: Optional[int]) -> bool:
    """True if ``value`` is within ``max_age_hours`` of now.

    If ``max_age_hours`` is falsy (None/0) there is no date filter -> always True.
    If the date is unknown/unparseable we keep the job (better to over-include
    than silently drop postings whose date format we failed to read).
    """
    if not max_age_hours:
        return True
    dt = parse_date(value)
    if dt is None:
        return True
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
    return dt >= cutoff


# --------------------------------------------------------------------------- #
# Provider contract
# --------------------------------------------------------------------------- #

class BaseProvider:
    """Contract implemented by every source.

    Subclasses set ``id``, ``label``, ``group`` and ``tier`` and implement
    :meth:`search`. ``search`` must never raise for expected failures (network
    errors, blocking, missing endpoints) — it should return ``[]`` and let the
    caller report status. Truly unexpected bugs may raise and are caught by the
    dispatcher in ``app.py``.
    """

    id: str = ""
    label: str = ""
    group: str = "Company Sites"   # "Job Boards" or "Company Sites"
    tier: str = "reliable"          # reliable | best_effort | experimental

    def search(
        self,
        query: str,
        location: str = "",
        level: str = "",
        max_age_hours: Optional[int] = None,
        limit: int = 25,
        **kwargs,
    ) -> list[Job]:
        raise NotImplementedError

    # Convenience for registry serialization.
    def meta(self) -> dict:
        return {"id": self.id, "label": self.label, "group": self.group, "tier": self.tier}
