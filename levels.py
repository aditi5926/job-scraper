"""Seniority-level handling: entry / mid / senior / staff.

Two jobs to do here, matching the approved "keyword + query" approach:

1. ``level_query_terms`` folds the chosen level into the search string sent to
   each source, so sources that search free text pre-filter for us.
2. ``matches_level`` / ``classify_level`` work on the returned job titles to
   post-filter and to label each row in the results table.
"""

from __future__ import annotations

import re

LEVELS = ["entry", "mid", "senior", "staff"]

# Keyword sets used for BOTH classification and post-filtering. Order matters in
# classify_level: we check staff -> senior -> entry -> mid so the strongest
# signal wins (e.g. "Senior Staff Engineer" -> staff).
LEVEL_KEYWORDS: dict[str, list[str]] = {
    "entry": [
        "intern", "internship", "graduate", "new grad", "new graduate",
        "junior", "jr", "entry level", "entry-level", "associate", "trainee",
        "apprentice", "fresher", "campus", "l3", "sde 1", "sde i", "sde-1",
    ],
    "mid": [
        "mid", "mid level", "mid-level", "intermediate", "sde 2", "sde ii",
        "sde-2", "software engineer ii", "engineer ii", "l4",
    ],
    "senior": [
        "senior", "sr.", "sr ", "lead", "sde 3", "sde iii", "software engineer iii",
        "engineer iii", "l5", "specialist",
    ],
    "staff": [
        "staff", "principal", "architect", "distinguished", "fellow",
        "head of", "director", "vp", "vice president", "l6", "l7", "l8",
    ],
}

# Terms actually injected into the source query for each level. Kept short so we
# don't over-constrain sources that match all words (e.g. Indeed).
LEVEL_QUERY_TERM: dict[str, str] = {
    "entry": "entry level",
    "mid": "",          # "mid" as a query word hurts recall on most boards
    "senior": "senior",
    "staff": "staff",
}


def _normalize(title: str) -> str:
    # Pad with spaces so word-boundary-ish substring checks behave.
    return f" {re.sub(r'[^a-z0-9+. ]', ' ', (title or '').lower())} "


def level_query_terms(level: str) -> str:
    """Return extra words to append to the search query for the given level."""
    return LEVEL_QUERY_TERM.get((level or "").lower(), "")


def classify_level(title: str) -> str:
    """Best-guess seniority label for a job title (for display). "" if unknown."""
    t = _normalize(title)
    for level in ("staff", "senior", "entry", "mid"):
        for kw in LEVEL_KEYWORDS[level]:
            needle = kw if kw.endswith(" ") else f" {kw} "
            # Allow keywords like "senior" to match "senior," etc. via substring
            # on the space-padded, punctuation-stripped title.
            if needle.strip() in t:
                return level
    return ""


def matches_level(title: str, wanted: str) -> bool:
    """True if ``title`` should be kept when the user asked for ``wanted``.

    No level filter (falsy / "any") keeps everything. For "mid" we also keep
    titles with no detectable seniority signal, since plain "Software Engineer"
    is effectively a mid-level posting and most boards don't tag it.
    """
    wanted = (wanted or "").lower()
    if wanted in ("", "any"):
        return True
    detected = classify_level(title)
    if wanted == "mid":
        return detected in ("mid", "")
    return detected == wanted
