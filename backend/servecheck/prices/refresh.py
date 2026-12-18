"""Fetch every enabled provider in parallel and record the outcome in the store.

One provider failing never blocks the others, and a failing provider keeps its last good offers, so a flaky API or
an expired key makes its prices stale rather than missing.
"""

from __future__ import annotations

import contextlib
import logging
import sys
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import IO

import httpx

from ..config import Settings
from .base import FetchContext, Provider
from .store import PriceStore, ProviderState

log = logging.getLogger(__name__)
USER_AGENT = "ServeCheck (+https://github.com/zackyalgiffari/servecheck)"


def _try_lock(f: IO[bytes]) -> bool:
    """Take an exclusive, non-blocking lock on an open file. False if another process holds it."""
    if sys.platform == "win32":
        import msvcrt  # noqa: PLC0415 - Windows only

        f.seek(0)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True
    import fcntl  # noqa: PLC0415 - POSIX only

    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _unlock(f: IO[bytes]) -> None:
    if sys.platform == "win32":
        import msvcrt  # noqa: PLC0415 - Windows only

        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        return
    import fcntl  # noqa: PLC0415 - POSIX only

    fcntl.flock(f, fcntl.LOCK_UN)


@contextlib.contextmanager
def exclusive(lock_path: Path) -> Iterator[bool]:
    """A cross-process lock, so the server and `servecheck prices refresh` never refresh at once.

    Yields False, without waiting, when another process holds it.
    """
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as f:
        if not _try_lock(f):
            yield False
            return
        try:
            yield True
        finally:
            _unlock(f)


def _secrets(settings: Settings) -> list[str]:
    values = (settings.hf_token, settings.runpod_api_key, settings.lambda_api_key, settings.gcp_api_key)
    return [v.get_secret_value() for v in values if v is not None and v.get_secret_value()]


def describe_error(e: Exception, settings: Settings) -> str:
    """A short reason for a failed fetch, safe to store, log and show on /api/v1/meta.

    HTTP errors are reduced to status and host, since their message holds the full URL, query string included.
    Any other message has every configured secret masked, in case an adapter puts one somewhere unexpected.
    """
    if isinstance(e, httpx.HTTPStatusError):
        return f"HTTP {e.response.status_code} from {e.request.url.host}"
    if isinstance(e, httpx.RequestError):
        try:
            host = e.request.url.host
        except RuntimeError:  # raised when the error has no request attached
            host = "the provider"
        return f"{type(e).__name__} while reaching {host}"
    message = f"{type(e).__name__}: {e}"
    for secret in _secrets(settings):
        message = message.replace(secret, "***")
    return message[:300]


def _run_one(provider: Provider, ctx: FetchContext, previous: ProviderState | None) -> ProviderState:
    state = ProviderState(provider.id, provider.name, provider.kind, attempted_at=ctx.now)
    if previous is not None:
        state.offers, state.fetched_at = previous.offers, previous.fetched_at
    if provider.id in ctx.settings.disabled_providers:
        state.status, state.offers, state.fetched_at = "disabled", [], None
        return state
    if reason := provider.missing_requirement(ctx.settings):
        state.status, state.error, state.offers, state.fetched_at = "skipped", reason, [], None
        return state
    try:
        offers = provider.fetch(ctx)
    except Exception as e:  # one provider's failure must not stop the refresh
        reason = describe_error(e, ctx.settings)
        log.warning("price refresh failed for %s: %s", provider.id, reason)
        state.status, state.error = "failed", reason
        return state
    if not offers:
        state.status, state.error = "failed", "the API returned no offers for GPUs ServeCheck can price"
        return state
    state.status, state.error, state.offers, state.fetched_at = "ok", None, offers, ctx.now
    log.info("prices from %s: %d offers", provider.id, len(offers))
    return state


def refresh_all(
    settings: Settings,
    store: PriceStore,
    providers: Sequence[Provider],
    only: set[str] | None = None,
    client: httpx.Client | None = None,
) -> dict[str, ProviderState]:
    """Refresh `providers` (or the ids in `only`) and save. Returns the states, or the current ones if another
    process is already refreshing."""
    with exclusive(store.path.with_suffix(".lock")) as acquired:
        if not acquired:
            log.info("another process is refreshing prices; skipping")
            return store.load()
        states = store.load()
        selected = [p for p in providers if only is None or p.id in only]
        now = datetime.now(UTC).replace(microsecond=0).isoformat()
        own_client = client is None
        http = client or httpx.Client(timeout=settings.http_timeout_s, headers={"User-Agent": USER_AGENT})
        try:
            ctx = FetchContext(http, settings, now)
            with ThreadPoolExecutor(max_workers=max(1, len(selected))) as pool:
                results = pool.map(lambda p: _run_one(p, ctx, states.get(p.id)), selected)
                for state in results:
                    states[state.id] = state
        finally:
            if own_client:
                http.close()
        # Providers no longer registered drop out of the store.
        known = {p.id for p in providers}
        states = {k: v for k, v in states.items() if k in known}
        store.save(states)
        return states
