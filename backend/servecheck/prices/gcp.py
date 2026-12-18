"""Google Cloud: the Cloud Billing Catalog API v1 for Compute Engine (needs GCP_API_KEY, a free API key).

GPU VMs are billed by component: the attached GPUs plus the machine family's vCPUs and memory. The catalog has no
whole-VM SKU, so each machine type below is the sum of its parts. Bundled Local SSD (A3, A2 Ultra) is not added; it
is under 1% of these VMs' price.

H200 (A3 Ultra) and B200 (A4) have no on-demand capacity on Google Cloud, nor A3 High with fewer than 8 GPUs, so they
are not offered here.
Docs: https://cloud.google.com/billing/docs/how-to/get-pricing-information-api
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..config import Settings
from ..pricing import Offer
from .base import FetchContext, Provider, ProviderError

SERVICE_ID = "6F81-5844-456A"  # Compute Engine
API = f"https://cloudbilling.googleapis.com/v1/services/{SERVICE_ID}/skus"
MAX_PAGES = 30


@dataclass(frozen=True)
class Machine:
    name: str
    gpu_key: str
    gpus: int
    vcpus: int
    memory_gib: float
    gpu_sku: str  # SKU description up to " running in"
    family: str  # "A3", "A2", "G2": prefix of the "<family> Instance Core/Ram" SKUs


MACHINES: tuple[Machine, ...] = (
    Machine("a3-highgpu-8g", "h100", 8, 208, 1872, "Nvidia H100 80GB GPU", "A3"),
    Machine("a2-ultragpu-1g", "a100", 1, 12, 170, "Nvidia Tesla A100 80GB GPU", "A2"),
    Machine("a2-ultragpu-2g", "a100", 2, 24, 340, "Nvidia Tesla A100 80GB GPU", "A2"),
    Machine("a2-ultragpu-4g", "a100", 4, 48, 680, "Nvidia Tesla A100 80GB GPU", "A2"),
    Machine("a2-ultragpu-8g", "a100", 8, 96, 1360, "Nvidia Tesla A100 80GB GPU", "A2"),
    Machine("g2-standard-4", "l4", 1, 4, 16, "Nvidia L4 GPU", "G2"),
    Machine("g2-standard-24", "l4", 2, 24, 96, "Nvidia L4 GPU", "G2"),
    Machine("g2-standard-48", "l4", 4, 48, 192, "Nvidia L4 GPU", "G2"),
    Machine("g2-standard-96", "l4", 8, 96, 384, "Nvidia L4 GPU", "G2"),
)
_EXCLUDE = ("Spot", "Preemptible", "Commitment", "Sole Tenancy", "DWS", "Custom", "Reserved")


def _price(sku: dict[str, Any]) -> float | None:
    try:
        rates = sku["pricingInfo"][0]["pricingExpression"]["tieredRates"]
        unit = rates[-1]["unitPrice"]
        if unit.get("currencyCode", "USD") != "USD":
            return None
        return int(unit.get("units") or 0) + int(unit.get("nanos") or 0) / 1e9
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def component_prices(skus: list[dict[str, Any]], regions: list[str]) -> dict[tuple[str, str], float]:
    """{(component, region): USD/hour}. Components are GPU SKU names and "<family> core" / "<family> ram"."""
    wanted = {m.gpu_sku for m in MACHINES}
    families = {m.family for m in MACHINES}
    out: dict[tuple[str, str], float] = {}
    for sku in skus:
        desc = sku.get("description", "")
        if (sku.get("category") or {}).get("usageType") != "OnDemand" or any(w in desc for w in _EXCLUDE):
            continue
        head = desc.split(" running in ")[0].strip()
        if head in wanted:
            component = head
        elif head.split(" Instance ")[0] in families and head.endswith((" Instance Core", " Instance Ram")):
            component = f"{head.split(' Instance ')[0]} {head.rsplit(' ', 1)[-1].lower()}"
        else:
            continue
        price = _price(sku)
        if price is None or price <= 0:
            continue
        for region in sku.get("serviceRegions", []):
            if region in regions:
                out[(component, region)] = price
    return out


def machine_prices(components: dict[tuple[str, str], float], regions: list[str]) -> list[tuple[Machine, str, float]]:
    """(machine, region, USD/hour) for each machine whose GPU, core and RAM prices are all known in a region."""
    out = []
    for m in MACHINES:
        for region in regions:
            gpu = components.get((m.gpu_sku, region))
            core = components.get((f"{m.family} core", region))
            ram = components.get((f"{m.family} ram", region))
            if gpu is not None and core is not None and ram is not None:
                out.append((m, region, m.gpus * gpu + m.vcpus * core + m.memory_gib * ram))
    return out


class GCP(Provider):
    id = "gcp"
    name = "Google Cloud"
    docs_url = "https://cloud.google.com/billing/docs/how-to/get-pricing-information-api"
    terms_url = "https://cloud.google.com/terms"

    def missing_requirement(self, settings: Settings) -> str | None:
        return None if settings.gcp_api_key else "GCP_API_KEY"

    def fetch(self, ctx: FetchContext) -> list[Offer]:
        key = ctx.settings.gcp_api_key
        if key is None:
            raise ProviderError("gcp: GCP_API_KEY is not set")
        skus: list[dict[str, Any]] = []
        params = {"pageSize": "5000"}
        headers = {"X-goog-api-key": key.get_secret_value()}  # a header, so the key never appears in a URL
        for _ in range(MAX_PAGES):
            data = ctx.client.get(API, params=params, headers=headers).raise_for_status().json()
            if not isinstance(data.get("skus"), list):
                raise ProviderError("gcp: response has no skus list")
            skus += data["skus"]
            if not data.get("nextPageToken"):
                break
            params["pageToken"] = data["nextPageToken"]
        regions = ctx.settings.gcp_region_list
        best: dict[str, tuple[str, float]] = {}
        for m, region, usd in machine_prices(component_prices(skus, regions), regions):
            if m.name not in best or usd < best[m.name][1]:
                best[m.name] = (region, usd)
        by_name = {m.name: m for m in MACHINES}
        return [
            self.offer(ctx, gpu_key=by_name[n].gpu_key, instance=n, num_gpus=by_name[n].gpus, hourly_usd=usd,
                       region=region, source_url=self.docs_url)
            for n, (region, usd) in sorted(best.items())
        ]  # fmt: skip
