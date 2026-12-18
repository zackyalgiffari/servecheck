"""The on-disk price cache: one JSON file with each provider's offers and the outcome of its last refresh.

Several API workers share the file. Writes are atomic (temp file + rename), and readers reload it when its mtime
changes, so a refresh in one process reaches the others without restarting them.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from ..pricing import Offer, PriceBook

Status = Literal["ok", "failed", "skipped", "disabled", "pending"]
SCHEMA_VERSION = 1


@dataclass
class ProviderState:
    id: str
    name: str
    kind: str
    status: Status = "pending"
    fetched_at: str | None = None  # last successful fetch; its offers are what the store holds
    attempted_at: str | None = None  # last attempt, successful or not
    error: str | None = None  # why the last attempt failed or was skipped
    offers: list[Offer] = field(default_factory=list)


def _parse_time(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts)
    except ValueError:
        return None


class PriceStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._mtime: float | None = None
        self._states: dict[str, ProviderState] = {}

    def load(self) -> dict[str, ProviderState]:
        """The provider states, re-read from disk when another process has written the file."""
        with self._lock:
            try:
                mtime = self.path.stat().st_mtime
            except FileNotFoundError:
                return dict(self._states)
            if mtime != self._mtime:
                self._states = self._read()
                self._mtime = mtime
            return dict(self._states)

    def _read(self) -> dict[str, ProviderState]:
        try:
            data = json.loads(self.path.read_text())
        except (OSError, json.JSONDecodeError):
            return {}
        if data.get("version") != SCHEMA_VERSION:
            return {}
        states = {}
        for pid, s in data.get("providers", {}).items():
            offers = [Offer.from_dict(o) for o in s.pop("offers", [])]
            states[pid] = ProviderState(**s, offers=offers)
        return states

    def save(self, states: dict[str, ProviderState]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": SCHEMA_VERSION,
            "providers": {
                pid: asdict(s) | {"offers": [o.as_dict() for o in s.offers]} for pid, s in sorted(states.items())
            },
        }
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".prices-", suffix=".json")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(payload, f, indent=1)
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        with self._lock:
            self._states = dict(states)
            self._mtime = self.path.stat().st_mtime

    def book(self) -> PriceBook:
        states = self.load().values()
        offers = [o for s in states for o in s.offers]
        times = [t for s in states if s.offers and (t := _parse_time(s.fetched_at))]
        return PriceBook(offers, min(times).isoformat() if times else None)

    def has_offers(self) -> bool:
        return any(s.offers for s in self.load().values())

    def needs_refresh(self, ttl_hours: float, now: datetime | None = None) -> bool:
        """True when nothing was ever attempted, or the oldest attempt is older than the TTL."""
        states = [s for s in self.load().values() if s.status != "disabled"]
        if not states:
            return True
        now = now or datetime.now(UTC)
        attempts = [_parse_time(s.attempted_at) for s in states]
        if any(a is None for a in attempts):
            return True
        return min(a for a in attempts if a is not None) < now - timedelta(hours=ttl_hours)
