"""Provider smoke test.

Runs each registered provider plus one custom example with a sample query and
prints a one-line status. Confirmed-clean sources (Zomato/Meesho/Amazon) should
return rows; best-effort/experimental ones may print 0 or a message without
crashing.

    python test_providers.py [query] [location]
"""

import sys

from providers import REGISTRY, make_custom, run_provider

QUERY = sys.argv[1] if len(sys.argv) > 1 else "software engineer"
LOCATION = sys.argv[2] if len(sys.argv) > 2 else ""


def show(provider):
    jobs, status = run_provider(
        provider, query=QUERY, location=LOCATION, level="any",
        max_age_hours=None, limit=5,
    )
    mark = "OK " if status["ok"] else "-- "
    line = f"{mark}{provider.label:<28} {status['count']:>3}  {status['message']}"
    print(line)
    if jobs:
        j = jobs[0]
        print(f"      e.g. {j.title}  |  {j.location}  |  {j.date_posted}  |  {j.url[:70]}")


def main():
    print(f"\nQuery: {QUERY!r}  Location: {LOCATION!r}\n" + "-" * 78)
    # Skip JobSpy boards by default in the smoke test — they are slow and often
    # rate-limited. Pass --jobspy to include them.
    include_jobspy = "--jobspy" in sys.argv
    for pid, provider in REGISTRY.items():
        if pid.startswith("jobspy:") and not include_jobspy:
            continue
        show(provider)

    print("-" * 78)
    print("Custom example (Lever / greenhouse):")
    for ats, slug in [("lever", "meesho"), ("greenhouse", "stripe")]:
        prov = make_custom(ats, slug)
        if prov:
            show(prov)
    print()


if __name__ == "__main__":
    main()
