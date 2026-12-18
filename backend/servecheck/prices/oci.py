"""Oracle Cloud (OCI): the public price list API (no key). GPUs are billed per GPU-hour, the same in every region.

OCI rents these GPUs as bare-metal shapes with a fixed number of GPUs, so each price becomes one offer for the whole
shape. Shapes and sizes: https://docs.oracle.com/iaas/Content/Compute/References/computeshapes.htm
"""

from __future__ import annotations

import re
from typing import Any

from ..pricing import Offer
from .base import FetchContext, Provider, ProviderError

API = "https://apexapps.oracle.com/pls/apex/cetools/api/v1/products/"

# The GPU named at the end of a price list item -> (ServeRoofline key, shape, GPUs per shape).
# "A100 - v2" is the 80 GB part (BM.GPU.A100-v2.8). Left out: H100T, GB200/GB300 (not modelled), RTX PRO 6000 (shape
# size unconfirmed), A10 and older parts.
GPUS: dict[str, tuple[str, str, int]] = {
    "H100": ("h100", "BM.GPU.H100.8", 8),
    "H200": ("h200", "BM.GPU.H200.8", 8),
    "B200": ("b200", "BM.GPU.B200.8", 8),
    "B300": ("b300", "BM.GPU.B300.8", 8),
    "MI300X": ("mi300x", "BM.GPU.MI300X.8", 8),
    "MI355X": ("mi355x", "BM.GPU.MI355X.8", 8),
    "A100 - v2": ("a100", "BM.GPU.A100-v2.8", 8),
    "L40S": ("l40s", "BM.GPU.L40S.4", 4),
}
_NAME = re.compile(r"Compute\s*-\s*GPU\s*-\s*(?P<gpu>.+?)\s*$")
_EXCLUDE = ("Commit", "Customer", "VMware", "Roving")


def parse(items: list[dict[str, Any]]) -> list[tuple[str, float]]:
    """(GPU name, USD per GPU-hour) for pay-as-you-go GPU items ServeCheck maps."""
    out = []
    for item in items:
        name = item.get("displayName", "")
        if item.get("metricName") != "GPU Per Hour" or any(w in name for w in _EXCLUDE):
            continue
        m = _NAME.search(name)
        if not m or m.group("gpu") not in GPUS:
            continue
        for loc in item.get("currencyCodeLocalizations", []):
            if loc.get("currencyCode") != "USD":
                continue
            for p in loc.get("prices", []):
                if p.get("model") == "PAY_AS_YOU_GO" and isinstance(p.get("value"), int | float) and p["value"] > 0:
                    out.append((m.group("gpu"), float(p["value"])))
    return out


class OCI(Provider):
    id = "oci"
    name = "Oracle Cloud"
    docs_url = "https://docs.oracle.com/iaas/Content/Billing/Tasks/signingup_topic-Estimating_Costs.htm"
    terms_url = "https://www.oracle.com/legal/terms.html"

    def fetch(self, ctx: FetchContext) -> list[Offer]:
        data = ctx.client.get(API, params={"currencyCode": "USD"}).raise_for_status().json()
        if not isinstance(data.get("items"), list):
            raise ProviderError("oci: response has no items list")
        best: dict[str, float] = {}
        for gpu, per_gpu in parse(data["items"]):
            best[gpu] = min(per_gpu, best.get(gpu, per_gpu))
        return [
            self.offer(ctx, gpu_key=GPUS[g][0], instance=GPUS[g][1], num_gpus=GPUS[g][2],
                       hourly_usd=per_gpu * GPUS[g][2], region="all regions", source_url=API)
            for g, per_gpu in sorted(best.items())
        ]  # fmt: skip
