"""Vast.ai: the public search API (no key) over a marketplace of independent hosts.

Marketplace prices are noisy, and the cheapest listing is often unreliable, so each (GPU, count) price is the 25th
percentile of verified, rentable on-demand offers, not the minimum. The API returns at most 64 offers per query, so
GPUs are queried one at a time.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from typing import Any

from ..pricing import Offer
from .base import FetchContext, Provider

API = "https://console.vast.ai/api/v0/bundles/"

# Vast gpu_name -> (ServeRoofline key, minimum GPU memory in MB to exclude smaller variants).
GPUS: dict[str, tuple[str, int]] = {
    "H100 SXM": ("h100", 0),
    "H200": ("h200", 0),
    "B200": ("b200", 0),
    "B300": ("b300", 0),
    "A100 SXM4": ("a100", 79_000),  # the 40 GB A100 shares this name
    "RTX A6000": ("rtxa6000", 0),
    "RTX PRO 6000 S": ("rtx6000pro", 0),
    "RTX PRO 4500": ("rtxpro4500ws", 0),
    "L40S": ("l40s", 0),
    "A40": ("a40", 0),
    "L4": ("l4", 0),
    "RTX 4090": ("rtx4090", 0),
    "RTX 5090": ("rtx5090", 0),
}
GPU_COUNTS = (1, 2, 4, 8)
MIN_OFFERS = 2
MIN_RELIABILITY = 0.97
PERCENTILE = 0.25


def query(gpu_name: str) -> dict[str, Any]:
    return {
        "gpu_name": {"eq": gpu_name},
        "num_gpus": {"in": list(GPU_COUNTS)},
        "rentable": {"eq": True},
        "verified": {"eq": True},
        "reliability2": {"gte": MIN_RELIABILITY},
        "type": "on-demand",
    }


def percentile(values: list[float], q: float) -> float:
    """Nearest-rank percentile."""
    s = sorted(values)
    return s[max(0, math.ceil(q * len(s)) - 1)]


def summarize(gpu_name: str, offers: list[dict[str, Any]]) -> list[tuple[int, float, int]]:
    """(GPU count, USD/hour, offers used) per count with enough offers."""
    _, min_ram = GPUS[gpu_name]
    by_count: dict[int, list[float]] = defaultdict(list)
    for o in offers:
        price, n = o.get("dph_total"), o.get("num_gpus")
        if o.get("gpu_name") != gpu_name or n not in GPU_COUNTS or not isinstance(price, int | float) or price <= 0:
            continue
        if (o.get("gpu_ram") or 0) < min_ram:
            continue
        by_count[n].append(float(price))
    return [(n, percentile(p, PERCENTILE), len(p)) for n, p in sorted(by_count.items()) if len(p) >= MIN_OFFERS]


class Vast(Provider):
    id = "vast"
    name = "Vast.ai"
    kind = "marketplace"
    docs_url = "https://docs.vast.ai/api-reference/search/search-offers"
    terms_url = "https://vast.ai/terms"

    def fetch(self, ctx: FetchContext) -> list[Offer]:
        out = []
        for gpu_name, (key, _) in GPUS.items():
            r = ctx.client.get(API, params={"q": json.dumps(query(gpu_name))}).raise_for_status().json()
            for n, price, used in summarize(gpu_name, r.get("offers", [])):
                out.append(
                    self.offer(ctx, gpu_key=key, instance=f"{n}x {gpu_name} (25th percentile of {used} offers)",
                               num_gpus=n, hourly_usd=price, region="marketplace", available=True, source_url=API)
                )  # fmt: skip
        return out
