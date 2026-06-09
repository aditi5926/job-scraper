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
# Location matching
# --------------------------------------------------------------------------- #
# Job sites emit locations in wildly different shapes — "MH, IN", "US, WA, Seattle",
# "Bangalore, Karnataka", "Remote" — so a naive substring filter either over-drops
# (a job in "Bangalore" when you searched "India") or under-drops (Amazon returning
# Seattle for an "India" search). We match at the COUNTRY level: we read a country
# only from the FIRST or LAST comma-separated field (where job sites put the country
# code/name), which avoids mistaking middle US state codes — "IN" (Indiana),
# "CA" (California), "HR" (in "MH, IN") — for countries. City/state queries fall
# back to substring matching.

# All ISO 3166-1 alpha-2 country codes.
_ISO2 = set(
    "ad ae af ag ai al am ao aq ar as at au aw ax az ba bb bd be bf bg bh bi bj bl "
    "bm bn bo bq br bs bt bv bw by bz ca cc cd cf cg ch ci ck cl cm cn co cr cu cv "
    "cw cx cy cz de dj dk dm do dz ec ee eg eh er es et fi fj fk fm fo fr ga gb gd "
    "ge gf gg gh gi gl gm gn gp gq gr gs gt gu gw gy hk hm hn hr ht hu id ie il im "
    "in io iq ir is it je jm jo jp ke kg kh ki km kn kp kr kw ky kz la lb lc li lk "
    "lr ls lt lu lv ly ma mc md me mf mg mh mk ml mm mn mo mp mq mr ms mt mu mv mw "
    "mx my mz na nc ne nf ng ni nl no np nr nu nz om pa pe pf pg ph pk pl pm pn pr "
    "ps pt pw py qa re ro rs ru rw sa sb sc sd se sg sh si sj sk sl sm sn so sr ss "
    "st sv sx sy sz tc td tf tg th tj tk tl tm tn to tr tt tv tw tz ua ug um us uy "
    "uz va vc ve vg vi vn vu wf ws ye yt za zm zw".split()
)

# Friendly names / aliases -> alpha-2 code (for queries and full-name locations).
_NAME2CODE = {
    "india": "in", "bharat": "in",
    "united states": "us", "united states of america": "us", "usa": "us", "america": "us",
    "united kingdom": "gb", "uk": "gb", "great britain": "gb", "britain": "gb", "england": "gb",
    "uae": "ae", "united arab emirates": "ae", "dubai": "ae", "abu dhabi": "ae",
    "canada": "ca", "germany": "de", "deutschland": "de", "france": "fr",
    "singapore": "sg", "australia": "au", "ireland": "ie",
    "netherlands": "nl", "holland": "nl", "japan": "jp", "china": "cn",
    "brazil": "br", "brasil": "br", "mexico": "mx", "spain": "es", "espana": "es",
    "italy": "it", "italia": "it", "poland": "pl", "philippines": "ph",
    "indonesia": "id", "vietnam": "vn", "egypt": "eg", "israel": "il",
    "switzerland": "ch", "sweden": "se", "south africa": "za", "south korea": "kr",
}


def _segment_country(seg: str) -> Optional[str]:
    """Map one location segment to a country code, if it clearly names a country."""
    s = seg.strip().lower()
    if not s:
        return None
    if s in _NAME2CODE:
        return _NAME2CODE[s]
    letters = re.sub(r"[^a-z]", "", s)
    if len(letters) == 2 and letters in _ISO2:
        return letters
    return None


def _countries_in(text: str) -> set:
    """Countries indicated by a location, read from its first/last fields + full names."""
    if not text:
        return set()
    segs = [p for p in re.split(r"[,/|]", text) if p.strip()]
    found = set()
    for seg in ({segs[0], segs[-1]} if segs else set()):
        c = _segment_country(seg)
        if c:
            found.add(c)
    # Multi-word country names appearing anywhere (e.g. "...United States").
    low = text.lower()
    for name, code in _NAME2CODE.items():
        if " " in name and name in low:
            found.add(code)
    return found


def location_matches(job_location: str, query_location: str) -> bool:
    """Heuristic, source-agnostic location filter.

    * Empty query -> matches everything.
    * Plain substring -> handles city/state/"remote" (e.g. "Bangalore", "New York").
    * Country-level match -> "India" matches "MH, IN" and rejects "US, WA, Seattle".
      If the job names a country, keep only when it matches; if the job names NO
      recognizable country (e.g. "Bangalore, Karnataka"), keep it — we can't disprove it.
    """
    if not query_location:
        return True
    jl = (job_location or "").lower()
    if not jl:
        return True  # unknown job location -> don't drop
    q_country = _segment_country(query_location)
    if q_country:
        # Country query: rely on country detection only. (Substring would wrongly
        # match "india" inside "Indianapolis", so we don't use it here.)
        job_countries = _countries_in(job_location)
        if not job_countries:
            return True  # job names no recognizable country -> can't disprove
        return q_country in job_countries
    # City/state/free-text query -> plain substring match.
    return query_location.strip().lower() in jl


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
