# Job Scraper

Search **job boards** and **company career sites** in one place, filtered by
**seniority level** (entry / mid / senior / staff) and **how recently** a job
was posted. Built for general public use — no Uber login or internal auth.

Plain HTML/CSS/JS frontend → Flask backend → pluggable scrapers. Deployable to
Render's free tier.

---

## What it searches

| Source | How | Reliability |
|---|---|---|
| LinkedIn, Indeed, Glassdoor, Google, ZipRecruiter | [JobSpy](https://github.com/speedyapply/JobSpy) | ✅ great locally; ⚠️ rate-limited from cloud IPs |
| **Zomato** | SmartRecruiters public API | ✅ reliable |
| **Meesho** | Lever public API | ✅ reliable |
| **Amazon** | amazon.jobs JSON | ✅ reliable |
| **Uber** | careers JSON (unofficial) | 🟡 best-effort |
| **Microsoft** | careers JSON (unofficial) | 🟡 best-effort |
| **Flipkart** | TurboHire | 🔴 needs one-time endpoint capture |
| **Swiggy** | MyNextHire | 🔴 needs one-time endpoint capture |
| **Any company** | Lever / SmartRecruiters / Greenhouse slug | ✅ reliable |

> **Add any company:** thousands of employers use Lever, SmartRecruiters, or
> Greenhouse. In the UI, use **"Add company by ATS slug"** — e.g. ATS `lever`,
> slug `stripe` → searches `jobs.lever.co/stripe`.

A source that fails or returns nothing shows up as a status chip; it never breaks
the rest of the search.

---

## Run locally

```bash
cd job_scraper
python -m venv venv && source venv/bin/activate     # optional
pip install -r requirements.txt
python app.py
# open http://localhost:5000
```

JobSpy boards (LinkedIn/Indeed/Glassdoor) work best **locally** from a normal
residential IP. From a cloud server they are frequently rate-limited — the
company career-site sources are unaffected.

### Smoke-test the providers

```bash
python test_providers.py
```

Hits each provider with a sample query and prints a count + first result.

---

## Deploy publicly (Render free tier)

1. Push this `job_scraper/` folder to a GitHub repo.
2. On [render.com](https://render.com): **New → Web Service**, connect the repo.
   `render.yaml` is picked up automatically (or set Build =
   `pip install -r requirements.txt`, Start =
   `gunicorn app:app --bind 0.0.0.0:$PORT`).
3. Deploy → you get a public `https://<name>.onrender.com` URL anyone can open.

Other hosts (Railway, Fly.io, PythonAnywhere) work too — they all run a standard
Flask/gunicorn app. The `Procfile` covers Heroku-style platforms.

> **Free-tier notes:** the service sleeps after inactivity (first request after a
> nap is slow), and shares an IP that LinkedIn/Indeed/Glassdoor may block. Use
> the company-career sources for reliable cloud results, or add proxies to JobSpy
> (`proxies=[...]` in `providers/jobspy_provider.py`).

---

## Capturing Swiggy / Flipkart endpoints

Both are JavaScript single-page apps with no server-discoverable API, so they
need a **one-time** capture:

1. Open the careers site in Chrome:
   - Flipkart: `https://flipkart.turbohire.co/dashboardv2?orgId=4d757ba0-3d57-448a-b82c-238ed87ac90f&type=0`
   - Swiggy: `https://careers.swiggy.com/`
2. **DevTools → Network → Fetch/XHR**, reload, and click around the job list.
3. Find the request that returns the job JSON. Note its **URL**, **method**
   (GET/POST), any **query params** or **request body**, and the **JSON path** to
   the list of jobs.
4. Paste those into the `ENDPOINT`, `METHOD`, `PARAMS`, `BODY`, `RESULTS_PATH`,
   and `FIELDS` constants at the top of `providers/flipkart.py` /
   `providers/swiggy.py` (each file has a worked example in comments).

Until configured, these two sources simply report "needs endpoint capture".

---

## Project layout

```
job_scraper/
├── app.py                  # Flask: serves frontend + /api/search, /api/sources
├── levels.py               # entry/mid/senior/staff keyword logic
├── providers/              # one module per source (see table above)
├── static/                 # index.html, style.css, app.js
├── test_providers.py       # provider smoke test
├── requirements.txt, Procfile, runtime.txt, render.yaml
└── README.md
```

## Legal / etiquette

Several sources use **unofficial** endpoints. This is intended for personal,
low-volume job searching. Respect each site's Terms of Service and rate limits;
don't hammer endpoints or use it commercially without permission.
