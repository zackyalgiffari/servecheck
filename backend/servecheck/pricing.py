"""Price offers and the lookup that turns them into one price per (GPU, GPU count) row.

Offers come from the provider adapters in `servecheck.prices`, through the on-disk store (`prices/store.py`).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any, Literal

OfferKind = Literal["cloud", "marketplace"]


@dataclass(frozen=True)
class Offer:
    gpu_key: str  # ServeRoofline GPU key, e.g. "h100"
    provider: str  # display name, e.g. "Azure"
    instance: str  # the provider's instance, shape or SKU name
    num_gpus: int
    hourly_usd: float  # for the whole instance
    region: str
    available: bool | None  # None when the provider does not say
    source: str  # provider id, e.g. "azure"
    source_url: str
    fetched_at: str
    kind: OfferKind = "cloud"

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Offer:
        fields = cls.__dataclass_fields__
        return cls(**{k: v for k, v in d.items() if k in fields})


@dataclass(frozen=True)
class Quote:
    """The price used for one (GPU, count) row."""

    offer: Offer
    usd_per_hour: float
    # No instance with exactly this many GPUs: the per-GPU price of another instance size times the count.
    estimated_from_per_gpu: bool


class PriceBook:
    def __init__(self, offers: Iterable[Offer], fetched_at: str | None = None):
        self.offers = list(offers)
        # The oldest successful fetch among the providers that contributed offers.
        self.fetched_at = fetched_at

    def providers(self) -> list[str]:
        return sorted({o.provider for o in self.offers})

    def gpu_keys(self) -> set[str]:
        return {o.gpu_key for o in self.offers}

    def quote(self, gpu_key: str, gpus: int, providers: list[str] | None = None) -> Quote | None:
        """Cheapest offer with exactly `gpus` GPUs; failing that, the cheapest per-GPU price times `gpus`."""
        allowed = set(providers) if providers else None
        pool = [o for o in self.offers if o.gpu_key == gpu_key and (allowed is None or o.provider in allowed)]
        if not pool:
            return None
        exact = [o for o in pool if o.num_gpus == gpus]
        if exact:
            best = min(exact, key=lambda o: o.hourly_usd)
            return Quote(best, best.hourly_usd, False)
        best = min(pool, key=lambda o: o.hourly_usd / o.num_gpus)
        return Quote(best, round(best.hourly_usd / best.num_gpus * gpus, 4), True)
