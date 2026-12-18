"""Local server guards (Host and Origin checks, limits, headers), price refresh and the Hugging Face config cache."""

import json

import httpx
import pytest
from conftest import seed_store
from fastapi.testclient import TestClient

from servecheck import models
from servecheck.config import Settings
from servecheck.main import create_app


def app_client(tmp_path, seed=True, **overrides) -> TestClient:
    overrides.setdefault("allowed_hosts", "localhost,127.0.0.1,::1,testserver")
    settings = Settings(_env_file=None, data_dir=tmp_path, refresh_on_start=False, **overrides)
    if seed:
        seed_store(settings.prices_path)
    return TestClient(create_app(settings), raise_server_exceptions=False)


def test_health(client):
    assert client.get("/api/health").json()["ok"] is True
    assert client.get("/api/ready").status_code in (404, 405)  # probes for shared hosting are gone


@pytest.mark.parametrize(
    ("host", "status"),
    [
        ("127.0.0.1:8000", 200),
        ("localhost:8000", 200),
        ("LocalHost", 200),
        ("[::1]:8000", 200),
        ("evil.example", 400),
        ("evil.example:8000", 400),
        ("127.0.0.1.evil.example", 400),
        ("", 400),
    ],
)
def test_host_check_blocks_dns_rebinding(tmp_path, host, status):
    with app_client(tmp_path, allowed_hosts="localhost,127.0.0.1,::1") as c:
        assert c.get("/api/health", headers={"host": host}).status_code == status


def test_allowed_hosts_can_be_widened(tmp_path):
    with app_client(tmp_path, allowed_hosts="localhost,servecheck.lan") as c:
        assert c.get("/api/health", headers={"host": "servecheck.lan:8000"}).status_code == 200
    with app_client(tmp_path, allowed_hosts="*") as c:
        assert c.get("/api/health", headers={"host": "anything.example"}).status_code == 200


def test_cross_site_writes_are_refused(tmp_path, base_req):
    with app_client(tmp_path) as c:
        evil = {"origin": "https://evil.example"}
        assert c.post("/api/v1/estimate", json=base_req, headers=evil).status_code == 403
        assert c.post("/api/v1/prices/refresh", headers={"origin": "null"}).status_code == 403
        assert c.get("/api/v1/meta", headers=evil).status_code == 200  # reads cannot be seen cross-origin anyway
        dev = {"origin": "http://127.0.0.1:5180"}  # the Vite dev server
        assert c.post("/api/v1/estimate", json=base_req, headers=dev).status_code == 200
        assert c.post("/api/v1/estimate", json=base_req).status_code == 200  # curl and the CLI send no Origin


def test_refresh_endpoint(tmp_path, monkeypatch):
    calls = []

    def fake_refresh(settings, store, providers, **kw):
        calls.append(len(providers))
        return store.load()

    monkeypatch.setattr("servecheck.main.refresh_all", fake_refresh)
    with app_client(tmp_path) as c:
        r = c.post("/api/v1/prices/refresh")
    assert r.status_code == 200 and calls == [7]
    assert {p["id"] for p in r.json()["provider_status"]} >= {"azure", "runpod"}


def test_meta_reports_provider_status(client):
    status = {p["id"]: p for p in client.get("/api/v1/meta").json()["provider_status"]}
    assert status["runpod"]["error"] == "RUNPOD_API_KEY" and status["azure"]["status"] == "pending"


def test_security_headers(client):
    h = client.get("/api/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in h["content-security-policy"]
    assert "content-security-policy" not in client.get("/api/docs").headers  # Swagger UI needs its CDN assets


def test_body_limit(tmp_path, base_req):
    with app_client(tmp_path, max_body_bytes=2048) as c:
        big = base_req | {"padding": "x" * 4096}
        assert c.post("/api/v1/estimate", json=big).status_code == 413
        # Without a Content-Length the stream is still counted.
        chunks = (b"x" * 1024 for _ in range(4))
        r = c.post("/api/v1/estimate", content=chunks, headers={"content-type": "application/json"})
        assert r.status_code == 413
        assert c.post("/api/v1/estimate", json=base_req).status_code == 200


def test_upload_limit(tmp_path):
    with app_client(tmp_path, max_upload_bytes=1024) as c:
        files = {"file": ("run.json", json.dumps({"x": "y" * 2048}), "application/json")}
        r = c.post("/api/v1/calibration", data={"gpu": "l40s", "repo": "Qwen/Qwen3-8B"}, files=files)
        assert r.status_code == 413


def test_unexpected_errors_hide_details(tmp_path, monkeypatch, base_req):
    def boom(*a, **k):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr("servecheck.main.run_estimate", boom)
    with app_client(tmp_path) as c:
        r = c.post("/api/v1/estimate", json=base_req)
    assert r.status_code == 500 and "secret" not in r.text


# Hugging Face config cache ---------------------------------------------------------------------------------------


@pytest.fixture
def hf(tmp_path, monkeypatch):
    """A fake huggingface.co. Returns the list of requested paths; set `hf.status[repo]` to fail a repo."""
    requests: list[str] = []
    status: dict[str, int] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.url.path)
        repo = "/".join(request.url.path.strip("/").split("/")[:2])
        if code := status.get(repo):
            return httpx.Response(code)
        if request.url.path.endswith("hf_quant_config.json"):
            return httpx.Response(404)
        return httpx.Response(
            200, json={"architectures": ["Qwen3ForCausalLM"], "auth": request.headers.get("authorization")}
        )

    settings = Settings(_env_file=None, data_dir=tmp_path, hf_cache_max_entries=2, HF_TOKEN="hf_test")
    monkeypatch.setattr(models, "get_settings", lambda: settings)
    monkeypatch.setattr(
        models, "_http_client", lambda headers: httpx.Client(transport=httpx.MockTransport(handler), headers=headers)
    )
    models._negative.clear()
    requests_status = type("HF", (), {"requests": requests, "status": status, "settings": settings})
    yield requests_status
    models._negative.clear()


def test_hf_config_is_cached_and_sent_with_token(hf):
    folder = models._cached_config_dir("org/model-a")
    assert json.loads((folder / "config.json").read_text())["auth"] == "Bearer hf_test"
    n = len(hf.requests)
    assert models._cached_config_dir("org/model-a") == folder and len(hf.requests) == n


def test_hf_negative_cache(hf):
    hf.status["org/gated"] = 401
    for _ in range(3):
        with pytest.raises(models.ModelError, match="gated or private"):
            models._cached_config_dir("org/gated")
    assert len(hf.requests) == 1


def test_hf_cache_is_bounded(hf):
    import os
    import time

    for i, name in enumerate(("a", "b", "c")):
        folder = models._cached_config_dir(f"org/{name}")
        t = time.time() - 100 + i
        os.utime(folder / "config.json", (t, t))
    remaining = sorted(p.parent.name for p in hf.settings.hf_cache_dir.glob("*/*/config.json"))
    assert remaining == ["b", "c"]


def test_hf_expired_entry_survives_a_network_error(hf):
    import os

    folder = models._cached_config_dir("org/model-a")
    old = 0
    os.utime(folder / "config.json", (old, old))
    hf.status["org/model-a"] = 500
    assert models._cached_config_dir("org/model-a") == folder


@pytest.mark.parametrize("repo", ["../etc", "org/../x", "a/b/c", "org/" + "x" * 200, "org/.hidden"])
def test_hf_repo_ids_are_validated(hf, repo):
    with pytest.raises(models.ModelError, match="not a Hugging Face repo id"):
        models._cached_config_dir(repo)
    assert hf.requests == []
