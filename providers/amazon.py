"""Amazon provider — amazon.jobs unofficial JSON search.

  GET https://www.amazon.jobs/en/search.json?base_query=&result_limit=&offset=&sort=recent

No auth. Verified during planning (returns a ``jobs`` array). Undocumented, so
field names can change — wrapped defensively.
"""

from __future__ import annotations

from .base import DEFAULT_TIMEOUT, SESSION, BaseProvider, Job, to_iso_date, within_age
from levels import classify_level, level_query_terms, matches_level

API = "https://www.amazon.jobs/en/search.json"


class AmazonProvider(BaseProvider):
    id = "amazon"
    label = "Amazon"
    group = "Company Sites"
    tier = "reliable"

    def search(self, query, location="", level="", max_age_hours=None, limit=25, **_) -> list[Job]:
        terms = " ".join(t for t in [query, level_query_terms(level)] if t).strip()
        params = {
            "base_query": terms,
            "loc_query": location,
            "result_limit": min(max(limit, 1), 100),
            "offset": 0,
            "sort": "recent",
        }
        resp = SESSION.get(API, params=params, timeout=DEFAULT_TIMEOUT)
        resp.raise_for_status()
        listings = resp.json().get("jobs", [])

        jobs: list[Job] = []
        for item in listings:
            title = item.get("title", "")
            if not matches_level(title, level):
                continue
            posted = item.get("posted_date") or item.get("updated_time")
            if not within_age(posted, max_age_hours):
                continue
            loc = item.get("location") or ", ".join(
                p for p in [item.get("city"), item.get("state"), item.get("country_code")] if p
            )
            path = item.get("job_path", "")
            url = f"https://www.amazon.jobs{path}" if path.startswith("/") else path
            jobs.append(
                Job(
                    source=self.label,
                    title=title,
                    company="Amazon",
                    location=loc,
                    level=classify_level(title),
                    date_posted=to_iso_date(posted),
                    url=url,
                    description=(item.get("description_short", "") or "")[:280],
                )
            )
        return jobs
