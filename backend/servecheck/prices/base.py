"""The provider adapter interface.

An adapter turns one provider's price API into `Offer`s for GPUs that ServeRoofline models. To add a provider:
subclass `Provider`, implement `fetch`, register it in `prices/__init__.py`, and add a fixture-based parser test
(see CONTRIBUTING.md, "Adding a price provider").
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar

import httpx

from ..config import Settings
from ..pricing import Offer, OfferKind
from .gpus import is_known


class ProviderError(RuntimeError):
    """A provider's API answered, but not in a form the adapter understands."""


@dataclass(frozen=True)
class FetchContext:
    client: httpx.Client
    settings: Settings
    now: str  # ISO 8601 timestamp of this refresh


class Provider(ABC):
    id: ClassVar[str]  # short, lowercase; used in settings and in the store
    name: ClassVar[str]  # shown to users
    kind: ClassVar[OfferKind] = "cloud"
    docs_url: ClassVar[str]  # the price API's documentation
    terms_url: ClassVar[str]  # the provider's terms, linked from docs/providers.md

    def missing_requirement(self, settings: Settings) -> str | None:
        """Why the adapter cannot run (a missing key, an absent extra), or None when it can."""
        return None

    @abstractmethod
    def fetch(self, ctx: FetchContext) -> list[Offer]:
        """All current on-demand offers. Raise on failure; the store keeps the last good data."""

    def offer(
        self,
        ctx: FetchContext,
        *,
        gpu_key: str,
        instance: str,
        num_gpus: int,
        hourly_usd: float,
        region: str,
        available: bool | None = None,
        source_url: str | None = None,
        kind: OfferKind | None = None,
    ) -> Offer:
        if not is_known(gpu_key):
            raise ProviderError(f"{self.id}: {gpu_key!r} is not a ServeRoofline GPU key")
        if num_gpus < 1 or not hourly_usd > 0:
            raise ProviderError(f"{self.id}: bad offer {instance} ({num_gpus} GPUs, ${hourly_usd}/h)")
        return Offer(
            gpu_key=gpu_key,
            provider=self.name,
            instance=instance,
            num_gpus=num_gpus,
            hourly_usd=round(float(hourly_usd), 4),
            region=region,
            available=available,
            source=self.id,
            source_url=source_url or self.docs_url,
            fetched_at=ctx.now,
            kind=kind or self.kind,
        )


def cheapest_per_instance(offers: list[Offer]) -> list[Offer]:
    """Keep one offer per (GPU, count, instance): the cheapest region. Keeps the price table small."""
    best: dict[tuple[str, int, str], Offer] = {}
    for o in offers:
        key = (o.gpu_key, o.num_gpus, o.instance)
        if key not in best or o.hourly_usd < best[key].hourly_usd:
            best[key] = o
    return sorted(best.values(), key=lambda o: (o.gpu_key, o.num_gpus, o.hourly_usd))
