"""Throughput and cost from a TPOT estimate.

ServeRoofline's TPOT already folds the prefill of arriving requests into each decode step (the k = running / osl
term of the paper's Equation 1), so `running / TPOT` is the steady-state output-token throughput of the server.
"""

from __future__ import annotations


def effective_concurrency(concurrency: int, running: int) -> int:
    """Requests decoded together: the KV cache may hold fewer than the requested concurrency."""
    return max(1, min(concurrency, running))


def throughput_tok_s(concurrency: int, running: int, tpot_ms: float) -> float:
    """Output tokens per second for the whole server."""
    if tpot_ms <= 0:
        raise ValueError("tpot_ms must be positive")
    return effective_concurrency(concurrency, running) * 1000.0 / tpot_ms


def per_user_tok_s(tpot_ms: float) -> float:
    """Output tokens per second one user sees while streaming."""
    if tpot_ms <= 0:
        raise ValueError("tpot_ms must be positive")
    return 1000.0 / tpot_ms


def usd_per_million_tokens(hourly_usd: float, tok_s: float) -> float:
    """Cost of one million output tokens at full, steady utilisation."""
    if tok_s <= 0:
        raise ValueError("tok_s must be positive")
    return hourly_usd / (tok_s * 3600.0) * 1e6


def with_margin(tpot_ms: float, error_pct: float) -> float:
    """TPOT raised by the median error of the closest test, for a conservative comparison with the target."""
    return tpot_ms * (1.0 + error_pct / 100.0)
