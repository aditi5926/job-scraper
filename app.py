"""Job Scraper — Flask backend.

Serves a static HTML/CSS/JS frontend and a small JSON API that fans out a search
across the selected providers concurrently and returns normalized, deduped jobs
plus a per-source status list.

Run locally:   python app.py        (http://localhost:5000)
Production:    gunicorn app:app     (see Procfile / render.yaml)
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor, as_completed

from flask import Flask, jsonify, request, send_from_directory

from providers import REGISTRY, custom_ats_options, make_custom, run_provider
from providers.base import location_matches

app = Flask(__name__, static_folder="static", static_url_path="")
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY", "dev-secret")

# Bounds to keep the free-tier host responsive.
MAX_WORKERS = 8
PER_SOURCE_TIMEOUT = 30  # seconds for a single provider's whole search
MAX_CUSTOM_COMPANIES = 10

# "Posted within" UI options -> hours. None = no date filter.
AGE_PRESETS = {
    "24h": 24,
    "3d": 72,
    "7d": 168,
    "30d": 720,
    "any": None,
}


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/sources")
def sources():
    """List fixed providers (grouped) and the custom-company ATS options."""
    grouped: dict[str, list[dict]] = {}
    for p in REGISTRY.values():
        grouped.setdefault(p.group, []).append(p.meta())
    return jsonify(
        {
            "groups": grouped,
            "custom_ats": custom_ats_options(),
            "age_presets": list(AGE_PRESETS.keys()),
            "levels": ["any", "entry", "mid", "senior", "staff"],
        }
    )


def _collect_providers(payload):
    """Resolve the requested fixed + custom providers into instances."""
    chosen = []
    for pid in payload.get("sources", []):
        if pid in REGISTRY:
            chosen.append(REGISTRY[pid])

    custom = payload.get("custom", {}) or {}
    count = 0
    for ats, slugs in custom.items():
        for slug in slugs or []:
            if count >= MAX_CUSTOM_COMPANIES:
                break
            prov = make_custom(ats, slug)
            if prov:
                chosen.append(prov)
                count += 1
    return chosen


@app.route("/api/search", methods=["POST"])
def search():
    payload = request.get_json(force=True, silent=True) or {}
    query = (payload.get("query") or "").strip()
    location = (payload.get("location") or "").strip()
    level = (payload.get("level") or "any").strip().lower()
    age_key = (payload.get("age") or "any").strip()
    max_age_hours = AGE_PRESETS.get(age_key, None)
    try:
        limit = int(payload.get("limit") or 25)
    except (TypeError, ValueError):
        limit = 25
    limit = max(1, min(limit, 100))

    providers = _collect_providers(payload)
    if not providers:
        return jsonify({"error": "Select at least one source."}), 400

    search_kwargs = dict(
        query=query, location=location, level=level,
        max_age_hours=max_age_hours, limit=limit,
        country_indeed=(payload.get("country_indeed") or "usa"),
    )

    jobs: list[dict] = []
    statuses: list[dict] = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {
            pool.submit(run_provider, p, **search_kwargs): p for p in providers
        }
        for fut in as_completed(futures):
            prov = futures[fut]
            try:
                provider_jobs, status = fut.result(timeout=PER_SOURCE_TIMEOUT)
            except Exception as exc:  # timeout or unexpected
                jobs_part, status = [], {
                    "source": prov.label, "id": prov.id, "ok": False,
                    "count": 0, "message": f"timed out / {type(exc).__name__}",
                }
                provider_jobs = jobs_part
            statuses.append(status)
            jobs.extend(j.to_dict() for j in provider_jobs)

    # Consistent, source-agnostic location filter (sources report locations in
    # incompatible formats, so we normalize here rather than per-provider).
    if location:
        jobs = [j for j in jobs if location_matches(j.get("location", ""), location)]
        kept = {}
        for j in jobs:
            kept[j["source"]] = kept.get(j["source"], 0) + 1
        for s in statuses:
            if s["ok"]:
                s["count"] = kept.get(s["source"], 0)
                if s["count"] == 0:
                    s["message"] = f"no jobs in “{location}”"

    deduped = _dedupe(jobs)
    deduped.sort(key=lambda j: j.get("date_posted") or "", reverse=True)
    statuses.sort(key=lambda s: s["source"].lower())
    return jsonify({"jobs": deduped, "status": statuses, "total": len(deduped)})


def _dedupe(jobs: list[dict]) -> list[dict]:
    seen = set()
    out = []
    for j in jobs:
        key = (
            (j.get("title") or "").strip().lower(),
            (j.get("company") or "").strip().lower(),
            (j.get("url") or "").strip().lower(),
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(j)
    return out


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
