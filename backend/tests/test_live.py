"""Live checks against the real provider APIs: `pytest -m live`. Not run by default.

They catch a provider changing its response format or naming, which the offline fixture tests cannot. Providers that
need a key are skipped when it is not set, in the environment or in the repo's .env.
"""

from datetime import UTC, datetime

import httpx
import pytest
import serveroofline as sr

from servecheck.config import ENV_FILES, Settings
from servecheck.prices import PROVIDERS, FetchContext

pytestmark = pytest.mark.live


@pytest.mark.parametrize("provider", PROVIDERS, ids=[p.id for p in PROVIDERS])
def test_provider_returns_sane_offers(provider):
    settings = Settings(_env_file=ENV_FILES)  # your own keys, from the environment or the repo's .env
    if reason := provider.missing_requirement(settings):
        pytest.skip(f"{provider.id} needs {reason}")
    with httpx.Client(timeout=60, headers={"User-Agent": "ServeCheck live test"}) as client:
        offers = provider.fetch(FetchContext(client, settings, datetime.now(UTC).isoformat()))
    assert offers, f"{provider.id} returned no offers"
    assert {o.gpu_key for o in offers} <= set(sr.GPUS)
    for o in offers:
        assert 0.05 <= o.hourly_usd / o.num_gpus <= 50, f"implausible per-GPU price: {o}"
