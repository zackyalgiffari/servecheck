"""RunPod: the REST v2 GPU catalog (needs RUNPOD_API_KEY with the catalog:read scope).

Prices are per GPU-hour, for Secure Cloud (RunPod's data centers) and Community Cloud (hosts on a marketplace); a pod
with n GPUs costs n times the price. RunPod's REST v1 and GraphQL APIs are deprecated, so they are not used.
Docs: https://docs.runpod.io/api-reference-v2/catalog/list-gpu-types
"""

from __future__ import annotations

from typing import Any, Literal

from ..config import Settings
from ..pricing import Offer
from .base import FetchContext, Provider, ProviderError

API = "https://api.runpod.io/v2/catalog/gpus"

# RunPod GPU id -> ServeRoofline key. Ids checked against RunPod's catalog on 2026-12-18. Left out: H100 PCIe and
# NVL, H200 NVL, A100 PCIe and 40 GB, B300 PC, RTX PRO 6000 Workstation and Max-Q, MIG slices.
GPUS: dict[str, str] = {
    "NVIDIA H100 80GB HBM3": "h100",
    "NVIDIA H200": "h200",
    "NVIDIA B200": "b200",
    "NVIDIA B300 SXM6 AC": "b300",
    "NVIDIA A100-SXM4-80GB": "a100",
    "NVIDIA RTX A6000": "rtxa6000",
    "NVIDIA RTX PRO 6000 Blackwell Server Edition": "rtx6000pro",
    "NVIDIA L40S": "l40s",
    "NVIDIA A40": "a40",
    "NVIDIA L4": "l4",
    "NVIDIA GeForce RTX 4090": "rtx4090",
    "NVIDIA GeForce RTX 5090": "rtx5090",
    "AMD Instinct MI300X OAM": "mi300x",
    "AMD Instinct MI350 OAM": "mi350x",
    "NVIDIA RTX PRO 4500 Blackwell Server Edition": "rtxpro4500",
    "NVIDIA RTX PRO 4500 Blackwell": "rtxpro4500ws",
}
GPU_COUNTS = (1, 2, 4, 8)
CloudKind = Literal["cloud", "marketplace"]
CLOUDS: tuple[tuple[str, str, CloudKind], ...] = (
    ("secure", "Secure Cloud", "cloud"),
    ("community", "Community Cloud", "marketplace"),
)


def parse(gpus: list[dict[str, Any]]) -> list[tuple[str, str, int, float, CloudKind]]:
    """(key, instance label, GPU count, USD/hour, offer kind) for every cloud and GPU count a pod can have."""
    out = []
    for g in gpus:
        key = GPUS.get(g.get("id", ""))
        if key is None:
            continue
        price, max_count = g.get("price") or {}, g.get("maxCount") or {}
        for field, label, kind in CLOUDS:
            per_gpu = price.get(field)
            if not g.get(field) or not isinstance(per_gpu, int | float) or per_gpu <= 0:
                continue
            for n in GPU_COUNTS:
                if n <= int(max_count.get(field) or 1):
                    out.append((key, f"{n}x {g.get('name', g['id'])}, {label}", n, per_gpu * n, kind))
    return out


class RunPod(Provider):
    id = "runpod"
    name = "RunPod"
    docs_url = "https://docs.runpod.io/api-reference-v2/catalog/list-gpu-types"
    terms_url = "https://www.runpod.io/legal/terms-of-service"

    def missing_requirement(self, settings: Settings) -> str | None:
        return None if settings.runpod_api_key else "RUNPOD_API_KEY"

    def fetch(self, ctx: FetchContext) -> list[Offer]:
        key = ctx.settings.runpod_api_key
        if key is None:
            raise ProviderError("runpod: RUNPOD_API_KEY is not set")
        r = ctx.client.get(API, headers={"Authorization": f"Bearer {key.get_secret_value()}"}).raise_for_status()
        gpus = r.json().get("gpus")
        if not isinstance(gpus, list):
            raise ProviderError("runpod: response has no gpus list")
        return [
            self.offer(ctx, gpu_key=gpu_key, instance=instance, num_gpus=n, hourly_usd=usd, region="any",
                       source_url=API, kind=kind)
            for gpu_key, instance, n, usd, kind in parse(gpus)
        ]  # fmt: skip
