"""One estimate request, end to end: resolve the model, build the rows, choose."""

from __future__ import annotations

import time

import serveroofline as sr

from . import estimator, recommend
from .config import SERVEROOFLINE_COMMIT
from .models import resolve
from .pricing import PriceBook
from .schemas import EstimateRequest, EstimateResponse


def serveroofline_info() -> dict[str, str]:
    return {
        "version": getattr(sr, "__version__", "?"),
        "commit": SERVEROOFLINE_COMMIT,
        "repo": "https://github.com/ymoslem/ServeRoofline",
        "paper": "https://arxiv.org/abs/2612.25078",
    }


def assumptions(req: EstimateRequest, book: PriceBook) -> list[str]:
    out = [
        "TPOT is ServeRoofline's estimate of the median time per output token (arXiv 2612.25078). "
        "It does not cover time to first token or tail latency.",
        "Throughput is min(concurrency, requests the KV cache holds) / TPOT at steady state. "
        "Cost per million output tokens assumes the server is busy all the time.",
        "Workload as in the paper: single-turn random prompts, prefix caching off, no speculative decoding, "
        "one node with tensor parallelism, BF16 KV cache.",
        "Prices are on-demand list prices fetched from each provider's API "
        f"(oldest fetch: {book.fetched_at or 'none yet'}); marketplace prices are the 25th percentile of "
        "current offers. Availability and prices change often.",
    ]
    if req.conservative:
        out.append(
            "Conservative mode: each TPOT is raised by the median error of the paper's closest test "
            "before it is compared with the target."
        )
    return out


def run_estimate(req: EstimateRequest, book: PriceBook) -> EstimateResponse:
    t0 = time.perf_counter()
    m = resolve(req.model.repo, req.model.config)
    rows, notices = estimator.build_rows(req, m, book)
    choice = recommend.choose(rows, req.target_tpot_ms, req.conservative, req.allow_estimated_prices)
    return EstimateResponse(
        model_label=m.label,
        model_name=m.name,
        model_source=m.source,
        precision=req.precision or m.precision,
        engine=req.engine,
        isl=req.isl,
        osl=req.osl,
        concurrency=req.concurrency,
        target_tpot_ms=req.target_tpot_ms,
        conservative=req.conservative,
        allow_estimated_prices=req.allow_estimated_prices,
        rows=rows,
        recommended=choice.recommended,
        alternatives=choice.alternatives,
        closest=choice.closest,
        summary=choice.summary,
        notices=notices,
        assumptions=assumptions(req, book),
        prices_fetched_at=book.fetched_at,
        serveroofline=serveroofline_info(),
        elapsed_ms=round((time.perf_counter() - t0) * 1000, 1),
    )
