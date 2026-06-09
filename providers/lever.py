"""Lever provider — powers Meesho and any other Lever company.

Public postings API (no auth):
  GET https://api.lever.co/v0/postings/{slug}?mode=json

Lever has no server-side keyword search, so we filter by the query client-side.
Verified during planning against slug ``meesho``.
"""

from __future__ import annotations

from typing import Optional

from .base import DEFAULT_TIMEOUT, SESSION, BaseProvider, Job, to_iso_date, within_age
from levels import classify_level, matches_level

API = "https://api.lever.co/v0/postings/{slug}"


def _text_matches(query: str, *fields: str) -> bool:
    if not query:
        return True
    hay = " ".join(f or "" for f in fields).lower()
    # All whitespace-separated query words must appear somewhere.
    return all(word in hay for word in query.lower().split())


class LeverProvider(BaseProvider):
    group = "Company Sites"
    tier = "reliable"

    def __init__(self, slug: str, label: Optional[str] = None):
        self.slug = slug
        self.id = f"lever:{slug}"
        self.label = label or f"{slug} (Lever)"

    def search(self, query, location="", level="", max_age_hours=None, limit=25, **_) -> list[Job]:
        resp = SESSION.get(
            API.format(slug=self.slug), params={"mode": "json"}, timeout=DEFAULT_TIMEOUT
        )
        resp.raise_for_status()
        postings = resp.json()

        jobs: list[Job] = []
        for item in postings:
            title = item.get("text", "")
            cats = item.get("categories", {}) or {}
            loc = cats.get("location", "") or ""
            if not _text_matches(query, title, item.get("descriptionPlain", "")):
                continue
            if location and location.lower() not in loc.lower():
                continue
            if not matches_level(title, level):
                continue
            posted = item.get("createdAt")
            if not within_age(posted, max_age_hours):
                continue
            jobs.append(
                Job(
                    source=self.label,
                    title=title,
                    company=self.slug.title(),
                    location=loc,
                    level=classify_level(title),
                    date_posted=to_iso_date(posted),
                    url=item.get("hostedUrl") or item.get("applyUrl", ""),
                    description=(item.get("descriptionPlain", "") or "")[:280],
                )
            )
            if len(jobs) >= limit:
                break
        return jobs
