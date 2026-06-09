"""Flipkart careers provider — TurboHire (pluggable, experimental).

Flipkart's careers run on TurboHire at:
  https://flipkart.turbohire.co/dashboardv2?orgId=4d757ba0-3d57-448a-b82c-238ed87ac90f

That page is a JavaScript single-page app: the job list is loaded by an XHR call
to a TurboHire API that we could not discover from the server side during
planning. To enable this source you capture that one request from your browser
(see README -> "Capturing Swiggy / Flipkart endpoints") and fill in ENDPOINT +
the small mapping below. Until then the source reports "needs endpoint capture"
and never breaks the rest of the search.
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

ORG_ID = "4d757ba0-3d57-448a-b82c-238ed87ac90f"

# ---- Fill these in after capturing the XHR from DevTools (see README) -------
# Example shape (yours may differ):
#   ENDPOINT = "https://api.turbohire.co/api/v1/careerpage/jobs"
#   METHOD   = "GET"
#   PARAMS   = {"organizationId": ORG_ID, "pageSize": 100}
#   BODY     = None
#   RESULTS_PATH = ("data", "jobs")   # nested keys to the list of postings
#   FIELDS   = {"title": "jobTitle", "location": "location",
#               "date": "publishedOn", "id": "jobId"}
#   JOB_URL  = "https://flipkart.turbohire.co/jobdetail/{id}"
ENDPOINT = None
METHOD = "GET"
PARAMS: dict = {}
BODY = None
RESULTS_PATH: tuple = ()
FIELDS = {"title": "title", "location": "location", "date": "createdOn", "id": "id"}
JOB_URL = "https://flipkart.turbohire.co/jobdetail/{id}"


def _dig(data, path):
    for key in path:
        if isinstance(data, dict):
            data = data.get(key, {})
        else:
            return []
    return data if isinstance(data, list) else []


class FlipkartProvider(BaseProvider):
    id = "flipkart"
    label = "Flipkart"
    group = "Company Sites"
    tier = "experimental"

    def search(self, query, location="", level="", max_age_hours=None, limit=25, **_) -> list[Job]:
        if not ENDPOINT:
            raise ProviderNotConfigured(
                "Flipkart (TurboHire) endpoint not captured yet — see README."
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
                    company="Flipkart",
                    location=loc,
                    level=classify_level(title),
                    date_posted=to_iso_date(posted),
                    url=JOB_URL.format(id=item.get(FIELDS["id"], "")),
                )
            )
            if len(jobs) >= limit:
                break
        return jobs
