"""Offline tests for each price adapter, against synthetic responses in tests/fixtures/prices/."""

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from servecheck.config import Settings
from servecheck.prices import PROVIDERS, FetchContext, ProviderError
from servecheck.prices.aws import AWS, filters
from servecheck.prices.azure import Azure
from servecheck.prices.base import Provider
from servecheck.prices.gcp import GCP
from servecheck.prices.lambda_ import Lambda, gpu_key
from servecheck.prices.oci import OCI
from servecheck.prices.runpod import RunPod
from servecheck.prices.vast import Vast, percentile

FIXTURES = Path(__file__).parent / "fixtures" / "prices"
NOW = "2026-12-18T00:00:00+00:00"


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text())


def keyed_settings(tmp_path, **extra) -> Settings:
    return Settings(
        _env_file=None,
        data_dir=tmp_path,
        RUNPOD_API_KEY="test-runpod",
        LAMBDA_API_KEY="test-lambda",
        GCP_API_KEY="test-gcp",
        **extra,
    )


def run(provider: Provider, handler, settings: Settings) -> list:
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        return provider.fetch(FetchContext(client, settings, NOW))


def by(offers, *fields):
    """Index offers by one field, or by a tuple of several."""
    key = (lambda o: getattr(o, fields[0])) if len(fields) == 1 else (lambda o: tuple(getattr(o, f) for f in fields))
    return {key(o): o for o in offers}


def test_registry_ids_are_unique_and_offers_are_validated(tmp_path):
    ids = [p.id for p in PROVIDERS]
    assert len(ids) == len(set(ids)) == 7
    ctx = FetchContext(httpx.Client(), keyed_settings(tmp_path), NOW)
    with pytest.raises(ProviderError, match="not a ServeRoofline GPU"):
        Azure().offer(ctx, gpu_key="h100-nvl", instance="x", num_gpus=1, hourly_usd=1, region="r")
    with pytest.raises(ProviderError, match="bad offer"):
        Azure().offer(ctx, gpu_key="h100", instance="x", num_gpus=1, hourly_usd=0, region="r")


def test_azure_paginates_and_keeps_cheapest_on_demand_linux_region(tmp_path):
    pages = fixture("azure")
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        return httpx.Response(200, json=pages["page2" if "page=2" in str(request.url) else "page1"])

    offers = run(Azure(), handler, keyed_settings(tmp_path))
    assert len(seen) == 2 and "armSkuName" in parse_qs(seen[0].query.decode())["$filter"][0]
    got = by(offers, "gpu_key")
    assert set(got) == {"h100", "mi300x"}
    assert got["h100"].hourly_usd == 90.0 and got["h100"].region == "region-a" and got["h100"].num_gpus == 8
    assert got["mi300x"].hourly_usd == 40.0 and got["mi300x"].source == "azure"


def test_azure_rejects_unexpected_shape(tmp_path):
    with pytest.raises(ProviderError):
        run(Azure(), lambda r: httpx.Response(200, json={"oops": 1}), keyed_settings(tmp_path))


def test_oci_scales_per_gpu_prices_to_the_shape(tmp_path):
    offers = run(OCI(), lambda r: httpx.Response(200, json=fixture("oci")), keyed_settings(tmp_path))
    got = by(offers, "gpu_key")
    assert set(got) == {"h100", "l40s", "a100"}  # H100T, Cloud@Customer, EUR-only and CPU items are dropped
    assert (got["h100"].instance, got["h100"].num_gpus, got["h100"].hourly_usd) == ("BM.GPU.H100.8", 8, 72.0)
    assert (got["l40s"].num_gpus, got["l40s"].hourly_usd) == (4, 12.0)
    assert got["a100"].hourly_usd == 32.0 and got["a100"].available is None


def test_vast_uses_a_percentile_and_filters_small_a100s(tmp_path):
    data = fixture("vast")

    def handler(request: httpx.Request) -> httpx.Response:
        q = json.loads(parse_qs(urlparse(str(request.url)).query)["q"][0])
        assert q["verified"] == {"eq": True} and q["rentable"] == {"eq": True}
        name = q["gpu_name"]["eq"]
        offers = data["offers"] if name == "RTX 4090" else data["a100"] if name == "A100 SXM4" else []
        return httpx.Response(200, json={"offers": offers})

    offers = run(Vast(), handler, keyed_settings(tmp_path))
    got = by(offers, "gpu_key", "num_gpus")
    # 1x: $0 offer dropped, 25th percentile of [0.3, 0.4, 0.5, 0.6]; 2x has one offer, too few; 3x is not a valid count.
    assert set(got) == {("rtx4090", 1), ("rtx4090", 4), ("a100", 1)}
    assert got[("rtx4090", 1)].hourly_usd == 0.3 and got[("rtx4090", 4)].hourly_usd == 1.7
    assert got[("a100", 1)].hourly_usd == 1.1  # the 40 GB listings are ignored
    assert all(o.kind == "marketplace" and o.available for o in offers)


def test_percentile_is_nearest_rank():
    assert percentile([4.0, 1.0, 3.0, 2.0], 0.25) == 1.0
    assert percentile([1.0, 2.0, 3.0, 4.0, 5.0], 0.25) == 2.0
    assert percentile([7.0], 0.25) == 7.0


def test_runpod_expands_counts_and_marks_community_as_marketplace(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer test-runpod"
        return httpx.Response(200, json=fixture("runpod"))

    offers = run(RunPod(), handler, keyed_settings(tmp_path))
    got = by(offers, "gpu_key", "num_gpus", "kind")
    assert len(offers) == 11
    assert got[("rtx4090", 8, "cloud")].hourly_usd == 4.0
    assert got[("rtx4090", 2, "marketplace")].hourly_usd == 0.6
    assert ("rtx4090", 4, "marketplace") not in got  # above Community Cloud's max count
    assert ("h100", 1, "marketplace") not in got  # community is false for this GPU
    assert ("mi300x", 2, "cloud") not in got and got[("mi300x", 1, "cloud")].hourly_usd == 2.5


def test_lambda_maps_exact_parts_and_reports_capacity(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer test-lambda"
        return httpx.Response(200, json=fixture("lambda"))

    offers = run(Lambda(), handler, keyed_settings(tmp_path))
    got = by(offers, "gpu_key")
    assert set(got) == {"h100", "a100", "rtxa6000"}  # H100 PCIe and the CPU instance are left out
    assert (got["h100"].num_gpus, got["h100"].hourly_usd, got["h100"].available) == (8, 30.0, True)
    assert got["a100"].available is False and got["a100"].region == "no capacity now"
    assert gpu_key("H100 (80 GB PCIe)") is None and gpu_key("B200 (180 GB SXM6)") == "b200"


def test_gcp_sums_gpu_core_and_ram_per_machine(tmp_path):
    pages = fixture("gcp")
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = parse_qs(request.url.query.decode())
        calls.append(params)
        assert request.headers["x-goog-api-key"] == "test-gcp" and "key" not in params
        return httpx.Response(200, json=pages["page2" if params.get("pageToken") == ["p2"] else "page1"])

    offers = run(GCP(), handler, keyed_settings(tmp_path))
    assert len(calls) == 2
    got = by(offers, "instance")
    # A3 core and RAM prices are missing, so no H100 machine; spot and custom SKUs are ignored.
    assert set(got) == {"g2-standard-4", "g2-standard-24", "g2-standard-48", "g2-standard-96"}
    assert got["g2-standard-4"].hourly_usd == pytest.approx(0.5 + 4 * 0.025 + 16 * 0.003)
    assert got["g2-standard-24"].num_gpus == 2 and got["g2-standard-4"].region == "us-central1"


def test_aws_parses_price_list_and_keeps_cheapest_region(tmp_path, monkeypatch):
    items = [json.dumps(i) for i in fixture("aws")["items"]]
    monkeypatch.setattr(AWS, "_products", lambda self, region: [*items, "not json"])
    offers = run(AWS(), lambda r: httpx.Response(500), keyed_settings(tmp_path))
    got = by(offers, "instance")
    assert set(got) == {"p5.48xlarge", "g6.xlarge"}  # $0 and unmapped instances are dropped
    assert got["p5.48xlarge"].hourly_usd == 45.0 and got["p5.48xlarge"].region == "us-west-2"
    f = {x["Field"]: x for x in filters("us-east-1")}
    assert f["marketoption"]["Value"] == "OnDemand" and f["instanceType"]["Type"] == "ANY_OF"


def test_requirements(tmp_path):
    bare = Settings(_env_file=None, data_dir=tmp_path)
    assert RunPod().missing_requirement(bare) == "RUNPOD_API_KEY"
    assert Lambda().missing_requirement(bare) == "LAMBDA_API_KEY"
    assert GCP().missing_requirement(bare) == "GCP_API_KEY"
    assert "AWS_ENABLED" in (AWS().missing_requirement(bare) or "")
    assert Azure().missing_requirement(bare) is None
    keyed = keyed_settings(tmp_path)
    assert RunPod().missing_requirement(keyed) is None
    for p in (RunPod(), Lambda(), GCP()):
        with pytest.raises(ProviderError):
            run(p, lambda r: httpx.Response(200, json={}), bare)
