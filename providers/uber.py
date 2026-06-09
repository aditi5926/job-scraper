"""Uber careers provider — best-effort.

Unofficial endpoint discovered from the careers site:
  POST https://www.uber.com/api/loadSearchJobsResults?localeCode=en
  header: x-csrf-token: x
  body:   {"params": {"query": "<text>", "location": [...]}, "page": 0, "limit": N}

Undocumented and may change or block; on any failure we return [] and let the
dispatcher report status so the rest of the search still succeeds.
"""

from __future__ import annotations

from .base import DEFAULT_TIMEOUT, SESSION, BaseProvider, Job, to_iso_date, within_age
from levels import classify_level, level_query_terms, matches_level

API = "https://www.uber.com/api/loadSearchJobsResults"


class UberProvider(BaseProvider):
    id = "uber"
    label = "Uber"
    group = "Company Sites"
    tier = "best_effort"

    def search(self, query, location="", level="", max_age_hours=None, limit=25, **_) -> list[Job]:
        terms = " ".join(t for t in [query, level_query_terms(level)] if t).strip()
        body = {
            "params": {"query": terms, "department": [], "location": []},
            "page": 0,
            "limit": min(max(limit, 1), 100),
        }
        resp = SESSION.post(
            API,
            params={"localeCode": "en"},
            json=body,
            headers={"x-csrf-token": "x", "Content-Type": "application/json"},
            timeout=DEFAULT_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        results = (data.get("data", {}) or {}).get("results", []) or data.get("results", [])

        jobs: list[Job] = []
        for item in results:
            title = item.get("title", "")
            if not matches_level(title, level):
                continue
            posted = item.get("creationDate") or item.get("updatedDate")
            if not within_age(posted, max_age_hours):
                continue
            locs = item.get("allLocations") or [item.get("location", {})]
            loc_str = ", ".join(
                p for p in [
                    (locs[0] or {}).get("city"),
                    (locs[0] or {}).get("region"),
                    (locs[0] or {}).get("countryName"),
                ] if p
            ) if locs else ""
            jid = item.get("id") or item.get("uuid", "")
            jobs.append(
                Job(
                    source=self.label,
                    title=title,
                    company="Uber",
                    location=loc_str,
                    level=classify_level(title),
                    date_posted=to_iso_date(posted),
                    url=f"https://www.uber.com/global/en/careers/list/{jid}/",
                    description=(item.get("description", "") or "")[:280],
                )
            )
            if len(jobs) >= limit:
                break
        return jobs
