"""SmartRecruiters provider — powers Zomato and any other SmartRecruiters company.

Public Posting API (no auth):
  GET https://api.smartrecruiters.com/v1/companies/{slug}/postings?q=&limit=&offset=

Verified during planning against slug ``Zomato1``.
"""

from __future__ import annotations

from typing import Optional

from .base import DEFAULT_TIMEOUT, SESSION, BaseProvider, Job, to_iso_date, within_age
from levels import classify_level, level_query_terms, matches_level

API = "https://api.smartrecruiters.com/v1/companies/{slug}/postings"


class SmartRecruitersProvider(BaseProvider):
    group = "Company Sites"
    tier = "reliable"

    def __init__(self, slug: str, label: Optional[str] = None):
        self.slug = slug
        self.id = f"smartrecruiters:{slug}"
        self.label = label or f"{slug} (SmartRecruiters)"

    def search(self, query, location="", level="", max_age_hours=None, limit=25, **_) -> list[Job]:
        terms = " ".join(t for t in [query, level_query_terms(level)] if t).strip()
        params = {"limit": min(max(limit, 1), 100), "offset": 0}
        if terms:
            params["q"] = terms
        if location:
            params["location"] = location

        resp = SESSION.get(
            API.format(slug=self.slug), params=params, timeout=DEFAULT_TIMEOUT
        )
        resp.raise_for_status()
        content = resp.json().get("content", [])

        jobs: list[Job] = []
        for item in content:
            title = item.get("name", "")
            if not matches_level(title, level):
                continue
            posted = item.get("releasedDate") or item.get("createdOn")
            if not within_age(posted, max_age_hours):
                continue
            loc = item.get("location", {}) or {}
            jobs.append(
                Job(
                    source=self.label,
                    title=title,
                    company=(item.get("company", {}) or {}).get("name", self.slug),
                    location=loc.get("fullLocation")
                    or ", ".join(p for p in [loc.get("city"), loc.get("country")] if p),
                    level=classify_level(title),
                    date_posted=to_iso_date(posted),
                    url=f"https://jobs.smartrecruiters.com/{self.slug}/{item.get('id')}",
                )
            )
        return jobs
