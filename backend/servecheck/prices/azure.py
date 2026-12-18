"""Azure: the public Retail Prices API (no key). Pay-as-you-go Linux VMs, cheapest region per VM size."""

from __future__ import annotations

from typing import Any

from ..pricing import Offer
from .base import FetchContext, Provider, ProviderError, cheapest_per_instance

API = "https://prices.azure.com/api/retail/prices"

# VM size -> (ServeRoofline key, GPUs). Left out on purpose: NC A100 v4 (A100 PCIe), NC H100 v5 (H100 NVL).
VM_SIZES: dict[str, tuple[str, int]] = {
    "Standard_ND96isr_H100_v5": ("h100", 8),
    "Standard_ND96isr_H200_v5": ("h200", 8),
    "Standard_ND96isr_MI300X_v5": ("mi300x", 8),
    "Standard_ND96amsr_A100_v4": ("a100", 8),
}
MAX_PAGES = 20


def parse(items: list[dict[str, Any]]) -> list[tuple[str, str, float]]:
    """(VM size, region, USD/hour) for pay-as-you-go Linux prices of the VM sizes ServeCheck maps."""
    out = []
    for x in items:
        sku = x.get("armSkuName")
        if sku not in VM_SIZES or x.get("unitOfMeasure") != "1 Hour" or x.get("type") != "Consumption":
            continue
        if any(w in x.get("skuName", "") for w in ("Spot", "Low Priority")) or "Windows" in x.get("productName", ""):
            continue
        price = x.get("retailPrice")
        if isinstance(price, int | float) and price > 0:
            out.append((sku, x.get("armRegionName", ""), float(price)))
    return out


class Azure(Provider):
    id = "azure"
    name = "Azure"
    docs_url = "https://learn.microsoft.com/rest/api/cost-management/retail-prices/azure-retail-prices"
    terms_url = "https://www.microsoft.com/licensing/terms"

    def fetch(self, ctx: FetchContext) -> list[Offer]:
        skus = " or ".join(f"armSkuName eq '{s}'" for s in VM_SIZES)
        flt = f"serviceName eq 'Virtual Machines' and priceType eq 'Consumption' and currencyCode eq 'USD' and ({skus})"
        url: str | None = API
        params: dict[str, str] | None = {"$filter": flt}
        items: list[dict[str, Any]] = []
        for _ in range(MAX_PAGES):
            if not url:
                break
            data = ctx.client.get(url, params=params).raise_for_status().json()
            if not isinstance(data.get("Items"), list):
                raise ProviderError("azure: response has no Items list")
            items += data["Items"]
            url, params = data.get("NextPageLink"), None  # the next link already carries the filter
        offers = [
            self.offer(ctx, gpu_key=VM_SIZES[sku][0], instance=sku, num_gpus=VM_SIZES[sku][1], hourly_usd=price,
                       region=region, source_url=API)
            for sku, region, price in parse(items)
        ]  # fmt: skip
        return cheapest_per_instance(offers)
