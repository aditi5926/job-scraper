"""JobSpy provider — wraps the ``python-jobspy`` library for the big job boards.

One JobSpy provider instance is registered per supported site (LinkedIn, Indeed,
Glassdoor, Google, ZipRecruiter) so users can toggle them individually in the UI.

Heads-up (documented in the README and surfaced in the UI): LinkedIn / Indeed /
Glassdoor frequently rate-limit or block requests coming from shared datacenter
IPs, so on a free cloud host these may return little or nothing. The company
career-site providers are unaffected.
"""

from __future__ import annotations

from .base import BaseProvider, Job, to_iso_date
from levels import classify_level, level_query_terms, matches_level

# UI id -> JobSpy site_name. Google here is JobSpy's Google Jobs source, which
# includes Google's own postings (the direct careers.google.com API is dead).
SITES = {
    "linkedin": "LinkedIn",
    "indeed": "Indeed",
    "glassdoor": "Glassdoor",
    "google": "Google",
    "zip_recruiter": "ZipRecruiter",
}


def _val(row, key, default=""):
    """Read a column from a pandas row, treating NaN/None as the default."""
    import pandas as pd

    if key not in row:
        return default
    v = row[key]
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return default
    return v


class JobSpyProvider(BaseProvider):
    group = "Job Boards"

    def __init__(self, site_key: str):
        self.site_key = site_key
        self.site_name = SITES[site_key]
        self.id = f"jobspy:{site_key}"
        self.label = self.site_name
        # LinkedIn/Indeed/Glassdoor are flaky from cloud IPs.
        self.tier = "best_effort" if site_key in ("linkedin", "glassdoor") else "reliable"

    def search(self, query, location="", level="", max_age_hours=None, limit=25,
               country_indeed="usa", **_) -> list[Job]:
        from jobspy import scrape_jobs  # imported lazily so the app boots without it

        terms = " ".join(t for t in [query, level_query_terms(level)] if t).strip()
        kwargs = dict(
            site_name=[self.site_key],  # JobSpy expects the lowercase key (e.g. "zip_recruiter")
            search_term=terms or query,
            location=location or None,
            results_wanted=min(max(limit, 1), 100),
            country_indeed=country_indeed,
            verbose=0,
        )
        if max_age_hours:
            kwargs["hours_old"] = max_age_hours
        if self.site_key == "google":
            # Google needs the filters baked into google_search_term.
            kwargs["google_search_term"] = " ".join(
                t for t in [terms or query, location, "jobs"] if t
            )

        df = scrape_jobs(**kwargs)
        if df is None or len(df) == 0:
            return []

        jobs: list[Job] = []
        for _, row in df.iterrows():
            title = str(_val(row, "title"))
            if not matches_level(title, level):
                continue
            min_amt = _val(row, "min_amount", None)
            max_amt = _val(row, "max_amount", None)
            jobs.append(
                Job(
                    source=self.label,
                    title=title,
                    company=str(_val(row, "company")),
                    location=str(_val(row, "location")),
                    level=classify_level(title),
                    date_posted=to_iso_date(_val(row, "date_posted", None)),
                    url=str(_val(row, "job_url")),
                    salary_min=float(min_amt) if min_amt not in ("", None) else None,
                    salary_max=float(max_amt) if max_amt not in ("", None) else None,
                    description=str(_val(row, "description"))[:280],
                )
            )
        return jobs
