"""Microsoft careers provider — best-effort.

Unofficial endpoint used by careers.microsoft.com:
  GET https://gcsservices.careers.microsoft.com/search/api/v1/search
      ?q=<text>&l=en_us&pg=1&pgSz=20&o=Recent&flt=true

Sometimes requires a bearer token; when it does we get a non-200 and return [].
"""

from __future__ import annotations

from .base import DEFAULT_TIMEOUT, SESSION, BaseProvider, Job, to_iso_date, within_age
from levels import classify_level, level_query_terms, matches_level

API = "https://gcsservices.careers.microsoft.com/search/api/v1/search"


class MicrosoftProvider(BaseProvider):
    id = "microsoft"
    label = "Microsoft"
    group = "Company Sites"
    tier = "best_effort"

    def search(self, query, location="", level="", max_age_hours=None, limit=25, **_) -> list[Job]:
        terms = " ".join(t for t in [query, level_query_terms(level)] if t).strip()
        params = {
            "q": terms,
            "l": "en_us",
            "pg": 1,
            "pgSz": min(max(limit, 1), 100),
            "o": "Recent",
            "flt": "true",
        }
        if location:
            params["lc"] = location
        resp = SESSION.get(
            API, params=params,
            headers={"X-CorrelationId": "job-scraper"}, timeout=DEFAULT_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        result = (data.get("operationResult", {}) or {}).get("result", {}) or {}
        listings = result.get("jobs", []) or []

        jobs: list[Job] = []
        for item in listings:
            title = item.get("title", "")
            if not matches_level(title, level):
                continue
            posted = item.get("postingDate") or item.get("postedDate")
            if not within_age(posted, max_age_hours):
                continue
            props = item.get("properties", {}) or {}
            locs = props.get("locations") or [props.get("primaryLocation", "")]
            jid = item.get("jobId", "")
            jobs.append(
                Job(
                    source=self.label,
                    title=title,
                    company="Microsoft",
                    location=", ".join(str(x) for x in locs if x)[:120],
                    level=classify_level(title),
                    date_posted=to_iso_date(posted),
                    url=f"https://jobs.careers.microsoft.com/global/en/job/{jid}",
                    description=(props.get("description", "") or "")[:280],
                )
            )
            if len(jobs) >= limit:
                break
        return jobs
