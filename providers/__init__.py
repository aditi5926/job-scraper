"""Provider registry + dispatch.

Exposes:
  * ``REGISTRY``      — ordered dict of {provider_id: provider instance} for the
                        fixed sources shown as checkboxes in the UI.
  * ``make_custom``   — build a provider for a user-supplied company slug
                        (Lever / SmartRecruiters / Greenhouse).
  * ``run_provider``  — execute one provider and return a (jobs, status) pair,
                        catching expected failures so one bad source can't sink
                        the whole search.
"""

from __future__ import annotations

from collections import OrderedDict

from .amazon import AmazonProvider
from .base import BaseProvider, Job, ProviderNotConfigured
from .flipkart import FlipkartProvider
from .greenhouse import GreenhouseProvider
from .jobspy_provider import SITES as JOBSPY_SITES
from .jobspy_provider import JobSpyProvider
from .lever import LeverProvider
from .microsoft import MicrosoftProvider
from .smartrecruiters import SmartRecruitersProvider
from .swiggy import SwiggyProvider
from .uber import UberProvider


def _build_registry() -> "OrderedDict[str, BaseProvider]":
    providers: list[BaseProvider] = []
    # Job boards (via JobSpy).
    for site_key in JOBSPY_SITES:
        providers.append(JobSpyProvider(site_key))
    # Company career sites.
    providers.append(SmartRecruitersProvider("Zomato1", "Zomato"))
    providers.append(LeverProvider("meesho", "Meesho"))
    providers.append(AmazonProvider())
    providers.append(UberProvider())
    providers.append(MicrosoftProvider())
    providers.append(FlipkartProvider())
    providers.append(SwiggyProvider())
    return OrderedDict((p.id, p) for p in providers)


REGISTRY: "OrderedDict[str, BaseProvider]" = _build_registry()

# Factories for user-added companies, keyed by the ATS name used in the UI.
_CUSTOM_FACTORIES = {
    "lever": LeverProvider,
    "smartrecruiters": SmartRecruitersProvider,
    "greenhouse": GreenhouseProvider,
}


def make_custom(ats: str, slug: str) -> BaseProvider | None:
    """Build a provider for a user-supplied ``ats`` + company ``slug``."""
    factory = _CUSTOM_FACTORIES.get(ats.lower().strip())
    slug = slug.strip()
    if not factory or not slug:
        return None
    return factory(slug)


def custom_ats_options() -> list[str]:
    return list(_CUSTOM_FACTORIES)


def run_provider(provider: BaseProvider, **kwargs) -> tuple[list[Job], dict]:
    """Run one provider, returning (jobs, status).

    ``status`` = {source, id, ok, count, message}. Expected failures (network
    errors, blocking, unconfigured pluggable sources) become ok=False with a
    human-readable message rather than raising.
    """
    status = {"source": provider.label, "id": provider.id, "ok": True, "count": 0, "message": ""}
    try:
        jobs = provider.search(**kwargs)
        status["count"] = len(jobs)
        if not jobs:
            status["message"] = "no matching jobs"
        return jobs, status
    except ProviderNotConfigured as exc:
        status.update(ok=False, message=str(exc))
    except Exception as exc:  # noqa: BLE001 - surface any source failure as status
        status.update(ok=False, message=f"{type(exc).__name__}: {exc}".split("\n")[0][:200])
    return [], status
