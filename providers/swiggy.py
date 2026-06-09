"""Swiggy careers provider — MyNextHire (pluggable, experimental).

Swiggy's careers run on the MyNextHire ATS at https://careers.swiggy.com/ (the
listing data is also reachable via swiggy.mynexthire.com). Like Flipkart, the
page is a JavaScript single-page app whose job-list XHR we could not discover
from the server side. Capture that one request from DevTools and fill in
ENDPOINT + the mapping below (see README). Until then this source reports
"needs endpoint capture" and never breaks the rest of the search.
"""

from __future__ import annotations

from .base import (
    DEFAULT_TIMEOUT,
    SESSION,
    BaseProvider,
    Job,
    ProviderNotConfigured,
    to_iso_date,
    within_age,
)
from levels import classify_level, matches_level

# ---- Fill these in after capturing the XHR from DevTools (see README) -------
# Example shape (yours may differ):
#   ENDPOINT = "https://swiggy.mynexthire.com/api/careers/jobs"
#   METHOD   = "POST"
#   PARAMS   = {}
#   BODY     = {"pageSize": 100, "pageNumber": 1}
#   RESULTS_PATH = ("data", "jobList")
#   FIELDS   = {"title": "jobTitle", "location": "location",
#               "date": "postedDate", "id": "reqId"}
#   JOB_URL  = "https://careers.swiggy.com/#/careers/{id}"
ENDPOINT = None
METHOD = "GET"
PARAMS: dict = {}
BODY = None
RESULTS_PATH: tuple = ()
FIELDS = {"title": "title", "location": "location", "date": "postedDate", "id": "id"}
JOB_URL = "https://careers.swiggy.com/#/careers/{id}"


def _dig(data, path):
    for key in path:
        if isinstance(data, dict):
            data = data.get(key, {})
        else:
            return []
    return data if isinstance(data, list) else []


class SwiggyProvider(BaseProvider):
    id = "swiggy"
    label = "Swiggy"
    group = "Company Sites"
    tier = "experimental"

    def search(self, query, location="", level="", max_age_hours=None, limit=25, **_) -> list[Job]:
        if not ENDPOINT:
            raise ProviderNotConfigured(
                "Swiggy (MyNextHire) endpoint not captured yet — see README."
            )

        if METHOD.upper() == "POST":
            resp = SESSION.post(ENDPOINT, params=PARAMS, json=BODY, timeout=DEFAULT_TIMEOUT)
        else:
            resp = SESSION.get(ENDPOINT, params=PARAMS, timeout=DEFAULT_TIMEOUT)
        resp.raise_for_status()
        listings = _dig(resp.json(), RESULTS_PATH) if RESULTS_PATH else resp.json()

        jobs: list[Job] = []
        for item in listings:
            title = str(item.get(FIELDS["title"], ""))
            if query and not all(w in title.lower() for w in query.lower().split()):
                continue
            if not matches_level(title, level):
                continue
            loc = str(item.get(FIELDS["location"], ""))
            if location and location.lower() not in loc.lower():
                continue
            posted = item.get(FIELDS["date"])
            if not within_age(posted, max_age_hours):
                continue
            jobs.append(
                Job(
                    source=self.label,
                    title=title,
                    company="Swiggy",
                    location=loc,
                    level=classify_level(title),
                    date_posted=to_iso_date(posted),
                    url=JOB_URL.format(id=item.get(FIELDS["id"], "")),
                )
            )
            if len(jobs) >= limit:
                break
        return jobs
