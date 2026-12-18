"""Lambda: the Cloud API's instance types (needs LAMBDA_API_KEY). Prices are per instance.

Docs: https://docs.lambda.com/api/cloud (OpenAPI spec at https://docs.lambda.com/api/cloud/spec.json)
"""

from __future__ import annotations

import re
from typing import Any

from ..config import Settings
from ..pricing import Offer
from .base import FetchContext, Provider, ProviderError

API = "https://cloud.lambda.com/api/v1/instance-types"

# gpu_description pattern -> ServeRoofline key. Only the SXM, 80 GB parts ServeRoofline models; H100 PCIe, A100 40 GB
# and GH200 are left out.
PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^H100 \(80 GB SXM5\)$"), "h100"),
    (re.compile(r"^H200 \(141 GB SXM5\)$"), "h200"),
    (re.compile(r"^B200 \(\d+ GB SXM6\)$"), "b200"),
    (re.compile(r"^A100 \(80 GB SXM4\)$"), "a100"),
    (re.compile(r"^A6000 \(48 GB\)$"), "rtxa6000"),
)


def gpu_key(description: str) -> str | None:
    return next((key for pattern, key in PATTERNS if pattern.match(description.strip())), None)


def parse(data: dict[str, Any]) -> list[tuple[str, str, int, float, str, bool]]:
    """(key, instance, GPUs, USD/hour, region, has capacity) per instance type ServeCheck maps."""
    out = []
    for entry in data.values():
        it = entry.get("instance_type") or {}
        key = gpu_key(it.get("gpu_description", ""))
        gpus = (it.get("specs") or {}).get("gpus")
        cents = it.get("price_cents_per_hour")
        if key is None or not isinstance(gpus, int) or gpus < 1 or not isinstance(cents, int) or cents <= 0:
            continue
        regions = entry.get("regions_with_capacity_available") or []
        region = regions[0].get("name", "") if regions else "no capacity now"
        out.append((key, it.get("name", ""), gpus, cents / 100, region, bool(regions)))
    return out


class Lambda(Provider):
    id = "lambda"
    name = "Lambda"
    docs_url = "https://docs.lambda.com/api/cloud"
    terms_url = "https://lambda.ai/legal/terms-of-service"

    def missing_requirement(self, settings: Settings) -> str | None:
        return None if settings.lambda_api_key else "LAMBDA_API_KEY"

    def fetch(self, ctx: FetchContext) -> list[Offer]:
        key = ctx.settings.lambda_api_key
        if key is None:
            raise ProviderError("lambda: LAMBDA_API_KEY is not set")
        r = ctx.client.get(API, headers={"Authorization": f"Bearer {key.get_secret_value()}"}).raise_for_status()
        data = r.json().get("data")
        if not isinstance(data, dict):
            raise ProviderError("lambda: response has no data object")
        return [
            self.offer(ctx, gpu_key=k, instance=name, num_gpus=n, hourly_usd=usd, region=region, available=avail,
                       source_url=API)
            for k, name, n, usd, region, avail in parse(data)
        ]  # fmt: skip
