"""The price cache on disk and the refresh that fills it."""

import os
import sys
import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from servecheck.config import Settings
from servecheck.prices.base import FetchContext, Provider, ProviderError
from servecheck.prices.refresh import exclusive, refresh_all
from servecheck.prices.store import PriceStore


class Fake(Provider):
    docs_url = "https://example.invalid"
    terms_url = "https://example.invalid"

    def __init__(self, pid: str, prices: list[float] | Exception, needs: str | None = None):
        self.id = pid
        self.name = pid.title()
        self.prices = prices
        self.needs = needs
        self.calls = 0

    def missing_requirement(self, settings: Settings) -> str | None:
        return self.needs

    def fetch(self, ctx: FetchContext) -> list:
        self.calls += 1
        if isinstance(self.prices, Exception):
            raise self.prices
        return [
            self.offer(ctx, gpu_key="h100", instance=f"{self.id}-{i}", num_gpus=1, hourly_usd=p, region="r")
            for i, p in enumerate(self.prices)
        ]


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, data_dir=tmp_path)


def refresh(settings, store, providers, **kw):
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))) as client:
        return refresh_all(settings, store, providers, client=client, **kw)


def test_empty_store(settings):
    store = PriceStore(settings.prices_path)
    assert store.load() == {} and not store.has_offers() and store.needs_refresh(24)
    assert store.book().offers == [] and store.book().fetched_at is None


def test_refresh_records_each_outcome(settings):
    store = PriceStore(settings.prices_path)
    providers = [Fake("good", [2.0, 3.0]), Fake("broken", ProviderError("boom")), Fake("nokey", [1.0], "SOME_KEY")]
    states = refresh(settings, store, providers)
    assert states["good"].status == "ok" and len(states["good"].offers) == 2
    assert states["broken"].status == "failed" and "boom" in (states["broken"].error or "")
    assert states["nokey"].status == "skipped" and states["nokey"].error == "SOME_KEY"
    assert providers[2].calls == 0
    assert store.has_offers() and {o.instance for o in store.book().offers} == {"good-0", "good-1"}
    assert not store.needs_refresh(24)


def test_a_failing_provider_keeps_its_last_good_offers(settings):
    store = PriceStore(settings.prices_path)
    refresh(settings, store, [Fake("p", [2.0])])
    first = store.load()["p"].fetched_at
    states = refresh(settings, store, [Fake("p", RuntimeError("API down"))])
    assert states["p"].status == "failed" and states["p"].fetched_at == first
    assert [o.hourly_usd for o in store.book().offers] == [2.0]


def test_an_empty_answer_counts_as_a_failure(settings):
    states = refresh(settings, PriceStore(settings.prices_path), [Fake("p", [])])
    assert states["p"].status == "failed" and "no offers" in (states["p"].error or "")


def test_disabled_and_unregistered_providers_drop_their_offers(tmp_path):
    settings = Settings(_env_file=None, data_dir=tmp_path, providers_disabled="b")
    store = PriceStore(settings.prices_path)
    refresh(Settings(_env_file=None, data_dir=tmp_path), store, [Fake("a", [1.0]), Fake("b", [2.0]), Fake("c", [3.0])])
    states = refresh(settings, store, [Fake("a", [1.0]), Fake("b", [2.0])])
    assert set(states) == {"a", "b"} and states["b"].status == "disabled" and not states["b"].offers


def test_refresh_only_some_providers(settings):
    store = PriceStore(settings.prices_path)
    a, b = Fake("a", [1.0]), Fake("b", [2.0])
    refresh(settings, store, [a, b])
    refresh(settings, store, [a, b], only={"b"})
    assert (a.calls, b.calls) == (1, 2)


def test_other_processes_see_a_new_file(settings):
    writer, reader = PriceStore(settings.prices_path), PriceStore(settings.prices_path)
    refresh(settings, writer, [Fake("a", [1.0])])
    assert len(reader.book().offers) == 1
    later = time.time() + 5
    refresh(settings, writer, [Fake("a", [1.0, 4.0])])
    os.utime(settings.prices_path, (later, later))  # coarse mtimes on some filesystems
    assert len(reader.book().offers) == 2


def test_unreadable_or_old_format_files_are_ignored(settings):
    settings.prices_path.parent.mkdir(parents=True, exist_ok=True)
    settings.prices_path.write_text("{not json")
    assert PriceStore(settings.prices_path).load() == {}
    settings.prices_path.write_text('{"version": 999, "providers": {}}')
    assert PriceStore(settings.prices_path).load() == {}


def test_needs_refresh_after_ttl(settings):
    store = PriceStore(settings.prices_path)
    refresh(settings, store, [Fake("a", [1.0])])
    assert not store.needs_refresh(24)
    assert store.needs_refresh(24, now=datetime.now(UTC) + timedelta(hours=25))


def test_concurrent_refresh_is_skipped(settings):
    store = PriceStore(settings.prices_path)
    provider = Fake("a", [1.0])
    with exclusive(settings.prices_path.with_suffix(".lock")) as held:
        assert held
        states = refresh(settings, store, [provider])
    assert states == {} and provider.calls == 0
    refresh(settings, store, [provider])  # released again
    assert provider.calls == 1


def test_windows_lock_path(settings, monkeypatch):
    """The msvcrt branch, exercised on any OS with a stand-in module."""
    calls: list[int] = []

    class FakeMsvcrt:
        LK_NBLCK, LK_UNLCK = 2, 0
        busy = False

        @classmethod
        def locking(cls, fd: int, mode: int, nbytes: int) -> None:
            if mode == cls.LK_NBLCK and cls.busy:
                raise OSError("locked")
            calls.append(mode)

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "msvcrt", FakeMsvcrt)
    provider = Fake("a", [1.0])
    refresh(settings, PriceStore(settings.prices_path), [provider])
    assert calls == [FakeMsvcrt.LK_NBLCK, FakeMsvcrt.LK_UNLCK] and provider.calls == 1
    FakeMsvcrt.busy = True
    assert refresh(settings, PriceStore(settings.prices_path), [provider])["a"].status == "ok"  # the saved state
    assert provider.calls == 1


def test_errors_never_carry_urls_or_secrets(tmp_path):
    settings = Settings(_env_file=None, data_dir=tmp_path, GCP_API_KEY="sk-very-secret")
    request = httpx.Request("GET", "https://api.example.invalid/v1/skus?key=sk-very-secret")
    http_error = httpx.HTTPStatusError("403", request=request, response=httpx.Response(403, request=request))
    leaky = RuntimeError("upstream said: bad key sk-very-secret")
    states = refresh(settings, PriceStore(settings.prices_path), [Fake("h", http_error), Fake("r", leaky)])
    assert states["h"].error == "HTTP 403 from api.example.invalid"
    assert states["r"].error == "RuntimeError: upstream said: bad key ***"
    assert "sk-very-secret" not in settings.prices_path.read_text()


def test_network_errors_name_only_the_host(settings):
    request = httpx.Request("GET", "https://api.example.invalid/path?token=abc")
    states = refresh(
        settings, PriceStore(settings.prices_path), [Fake("n", httpx.ConnectError("boom", request=request))]
    )
    assert states["n"].error == "ConnectError while reaching api.example.invalid"
