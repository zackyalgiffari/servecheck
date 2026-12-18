"""Pick the cheapest setup that meets the latency target."""

from __future__ import annotations

from dataclasses import dataclass

from .schemas import Row


@dataclass
class Choice:
    recommended: Row | None
    alternatives: list[Row]
    closest: Row | None
    summary: str


def _label(r: Row) -> str:
    return f"{r.gpus}× {r.gpu_name}"


def _rentable(r: Row, allow_estimated_prices: bool) -> bool:
    return r.usd_per_m_tokens is not None and (allow_estimated_prices or not r.price_estimated_from_per_gpu)


def choose(
    rows: list[Row], target_ms: float, conservative: bool, allow_estimated_prices: bool = False, n_alternatives: int = 3
) -> Choice:
    """Candidates start, hold every request at once, meet the target (with the error margin in conservative mode)
    and have a price for an instance with exactly that many GPUs (or any price, with `allow_estimated_prices`).
    They rank by cost per million output tokens, then by hourly price, then by TPOT."""
    candidates = sorted(
        (r for r in rows if r.meets_target and _rentable(r, allow_estimated_prices)),
        key=lambda r: (r.usd_per_m_tokens, r.usd_per_hour, r.tpot_ms),
    )
    margin = " with its error margin" if conservative else ""
    if candidates:
        best = candidates[0]
        share = " (priced as a share of a larger instance)" if best.price_estimated_from_per_gpu else ""
        provider = best.offer.provider if best.offer else "an unknown provider"
        summary = (
            f"{_label(best)} on {provider}{share} is the cheapest setup whose estimated TPOT"
            f"{margin} ({best.tpot_compare_ms:.1f} ms) meets the {target_ms:g} ms target, at "
            f"${best.usd_per_m_tokens:.3f} per million output tokens."
        )
        return Choice(best, candidates[1 : 1 + n_alternatives], None, summary)

    unpriced = [r for r in rows if r.meets_target and not _rentable(r, allow_estimated_prices)]
    runnable = [r for r in rows if r.status in ("ok", "may_not_start") and r.tpot_compare_ms is not None]
    if not runnable:
        return Choice(None, [], None, "No GPU in the selection can run this model; allow more GPUs per server.")
    closest = min(runnable, key=lambda r: (r.queueing, r.tpot_compare_ms))
    parts = [f"No priced setup meets the {target_ms:g} ms target{margin}."]
    if unpriced:
        parts.append(
            f"{', '.join(_label(r) for r in unpriced[:3])} meet it, but no provider in the snapshot rents "
            "that exact GPU count."
        )
    parts.append(
        f"The fastest is {_label(closest)} at {closest.tpot_compare_ms:.1f} ms"
        + (" (some requests would queue)" if closest.queueing else "")
        + "."
    )
    parts.append("Try a higher target, a lower concurrency, more GPUs, or FP8 weights.")
    return Choice(None, [], closest, " ".join(parts))
