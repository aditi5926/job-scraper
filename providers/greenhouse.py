"""Greenhouse provider — generic coverage for any Greenhouse-hosted board.

Public board API (no auth):
  GET https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true

Many tech companies use Greenhouse, so exposing this as a generic slug input
gives broad extra coverage for free. No default company is registered; users
add a slug from the UI.
"""

from __future__ import annotations

from typing import Optional

from .base import DEFAULT_TIMEOUT, SESSION, BaseProvider, Job, to_iso_date, within_age
from levels import classify_level, matches_level

API = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"


def _text_matches(query: str, *fields: str) -> bool:
    if not query:
        return True
    hay = " ".join(f or "" for f in fields).lower()
    return all(word in hay for word in query.lower().split())


class GreenhouseProvider(BaseProvider):
    group = "Company Sites"
    tier = "reliable"

    def __init__(self, slug: str, label: Optional[str] = None):
        self.slug = slug
        self.id = f"greenhouse:{slug}"
        self.label = label or f"{slug} (Greenhouse)"

    def search(self, query, location="", level="", max_age_hours=None, limit=25, **_) -> list[Job]:
        resp = SESSION.get(
            API.format(slug=self.slug), params={"content": "true"}, timeout=DEFAULT_TIMEOUT
        )
        resp.raise_for_status()
        listings = resp.json().get("jobs", [])

        jobs: list[Job] = []
        for item in listings:
            title = item.get("title", "")
            loc = (item.get("location", {}) or {}).get("name", "")
            if not _text_matches(query, title, item.get("content", "")):
                continue
            if location and location.lower() not in loc.lower():
                continue
            if not matches_level(title, level):
                continue
            posted = item.get("updated_at") or item.get("first_published")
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
                    url=item.get("absolute_url", ""),
                )
            )
            if len(jobs) >= limit:
                break
        return jobs
