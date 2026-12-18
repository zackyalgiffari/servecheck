"""Test setup: an isolated data directory, no background price refresh, and a store seeded with synthetic offers."""

import json
import os
import tempfile
from pathlib import Path

# Before any servecheck import: settings are read once and cached.
_DATA = tempfile.mkdtemp(prefix="servecheck-test-")
os.environ["SERVECHECK_DATA_DIR"] = _DATA
os.environ["SERVECHECK_REFRESH_ON_START"] = "false"
os.environ["SERVECHECK_FRONTEND_DIST"] = str(Path(_DATA) / "no-frontend")
os.environ["SERVECHECK_ALLOWED_HOSTS"] = "localhost,127.0.0.1,::1,testserver"  # TestClient sends Host: testserver
for var in ("HF_TOKEN", "RUNPOD_API_KEY", "LAMBDA_API_KEY", "GCP_API_KEY", "SERVECHECK_AWS_ENABLED"):
    os.environ.pop(var, None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from servecheck.config import Settings, get_settings  # noqa: E402

# A developer's own .env (with real keys) must not leak into the tests.
Settings.model_config["env_file"] = None
from servecheck.main import create_app  # noqa: E402
from servecheck.prices.store import PriceStore, ProviderState  # noqa: E402
from servecheck.pricing import Offer  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
FETCHED_AT = "2026-12-18T00:00:00+00:00"


def synthetic_offers() -> list[Offer]:
    rows = json.loads((FIXTURES / "offers.json").read_text())["offers"]
    return [
        Offer.from_dict({"source": "test", "source_url": "https://example.invalid", "fetched_at": FETCHED_AT, **r})
        for r in rows
    ]


def seed_store(path: Path) -> PriceStore:
    store = PriceStore(path)
    store.save({"test": ProviderState("test", "Test", "cloud", "ok", FETCHED_AT, FETCHED_AT, None, synthetic_offers())})
    return store


@pytest.fixture(scope="session")
def settings() -> Settings:
    return get_settings()


@pytest.fixture(scope="session")
def client(settings):
    seed_store(settings.prices_path)
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def base_req():
    return {"model": {"repo": "Qwen/Qwen3-8B"}, "concurrency": 8, "target_tpot_ms": 50}
