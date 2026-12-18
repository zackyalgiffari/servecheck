import time

import pytest
import serveroofline as sr


def test_meta(client):
    r = client.get("/api/v1/meta")
    assert r.status_code == 200
    m = r.json()
    assert len(m["gpus"]) == len(sr.GPUS)
    assert any(x["repo"] == "Qwen/Qwen3-8B" for x in m["models"])
    assert m["prices_fetched_at"] and m["providers"]


def test_estimate_builtin(client, base_req):
    r = client.post("/api/v1/estimate", json=base_req)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["model_name"] == "Qwen3-8B" and d["precision"] == "bf16"
    assert len(d["rows"]) == len(sr.GPUS) * 4
    ok = [x for x in d["rows"] if x["status"] == "ok"]
    assert ok and all(x["tpot_ms"] > 0 and x["tpot_ms"] >= x["roofline_ms"] * 0.5 for x in ok)
    rec = d["recommended"]
    assert rec is not None and rec["meets_target"] and rec["usd_per_m_tokens"] > 0
    assert rec["tpot_compare_ms"] <= 50
    # The recommendation is the cheapest that meets the target among instances rented at that exact GPU count.
    priced = [
        x
        for x in d["rows"]
        if x["meets_target"] and x["usd_per_m_tokens"] is not None and not x["price_estimated_from_per_gpu"]
    ]
    assert not rec["price_estimated_from_per_gpu"]
    assert rec["usd_per_m_tokens"] == min(x["usd_per_m_tokens"] for x in priced)


def test_conservative_mode_raises_tpot(client, base_req):
    on = client.post("/api/v1/estimate", json=base_req).json()
    off = client.post("/api/v1/estimate", json=base_req | {"conservative": False}).json()
    row_on = next(x for x in on["rows"] if x["id"] == "h100x1")
    row_off = next(x for x in off["rows"] if x["id"] == "h100x1")
    assert row_off["tpot_compare_ms"] == pytest.approx(row_off["tpot_ms"])
    assert row_on["tpot_compare_ms"] == pytest.approx(row_on["tpot_ms"] * (1 + row_on["error_pct"] / 100))


def test_amd_rows_low_confidence(client, base_req):
    d = client.post("/api/v1/estimate", json=base_req | {"gpus": ["mi300x", "h100"]}).json()
    assert all(x["low_confidence"] for x in d["rows"] if x["vendor"] == "amd" and x["status"] == "ok")


def test_large_model_does_not_fit_on_small_gpu(client):
    req = {"model": {"repo": "nvidia/Llama-3.3-70B-Instruct-FP8"}, "gpus": ["l4"], "gpu_counts": [1, 2]}
    d = client.post("/api/v1/estimate", json=req).json()
    assert {x["status"] for x in d["rows"]} == {"not_fit"}
    assert d["recommended"] is None


def test_unsupported_architecture_is_422(client):
    config = {
        "architectures": ["MistralForCausalLM"],
        "model_type": "mistral",
        "hidden_size": 4096,
        "num_hidden_layers": 32,
        "num_attention_heads": 32,
        "num_key_value_heads": 8,
        "intermediate_size": 14336,
        "vocab_size": 32768,
        "torch_dtype": "bfloat16",
    }
    r = client.post("/api/v1/estimate", json={"model": {"config": config}})
    assert r.status_code == 422
    assert "Supported" in r.json()["detail"]


@pytest.mark.parametrize("repo", ["../../etc/passwd", "a/b/c", "..//x", "./.."])
def test_bad_repo_ids_rejected_without_network(client, repo):
    r = client.post("/api/v1/estimate", json={"model": {"repo": repo}})
    assert r.status_code == 422


def test_request_validation(client, base_req):
    assert client.post("/api/v1/estimate", json=base_req | {"gpu_counts": [3]}).status_code == 422
    assert client.post("/api/v1/estimate", json=base_req | {"gpus": ["nope"]}).status_code == 422
    assert client.post("/api/v1/estimate", json={"model": {}}).status_code == 422


def test_full_grid_under_five_seconds(client, base_req):
    t0 = time.perf_counter()
    r = client.post("/api/v1/estimate", json=base_req)
    assert r.status_code == 200
    assert time.perf_counter() - t0 < 5.0


def _bench(tpot_ms, model_id="Qwen/Qwen3-8B", n=80, isl=1024, osl=1024):
    return {
        "median_tpot_ms": tpot_ms,
        "max_concurrency": 8,
        "completed": n,
        "failed": 0,
        "total_input_tokens": int(n * 0.9 * isl),
        "total_output_tokens": int(n * 0.9 * osl),
        "model_id": model_id,
    }


def _calibrate(client, bench, **form):
    import json

    data = {"gpu": "l40s", "gpus": "1", "repo": "Qwen/Qwen3-8B"} | form
    return client.post(
        "/api/v1/calibration", data=data, files={"file": ("run.json", json.dumps(bench), "application/json")}
    )


def test_calibration_round_trip(client, base_req):
    r = _calibrate(client, _bench(30.0))
    assert r.status_code == 200, r.text
    cal = r.json()
    assert cal["gpu_key"] == "l40s" and cal["model"] == "Qwen3-8B" and cal["factor"] > 0
    d = client.post("/api/v1/estimate", json=base_req | {"calibration": cal}).json()
    row = next(x for x in d["rows"] if x["id"] == "l40sx1")
    assert row["calibrated"] and row["method"] == "calibrated"
    assert row["calibrated_ms"] == pytest.approx(row["roofline_ms"] * cal["factor"])
    # Only the exact setup is calibrated.
    assert not any(x["calibrated"] for x in d["rows"] if x["id"] != "l40sx1")


def test_calibration_for_other_model_is_not_applied(client):
    cal = _calibrate(client, _bench(30.0)).json()
    d = client.post("/api/v1/estimate", json={"model": {"repo": "Qwen/Qwen3-4B"}, "calibration": cal}).json()
    assert not any(x["calibrated"] for x in d["rows"])
    assert any("not applied" in n for n in d["notices"])


def test_calibration_rejects_bad_runs(client):
    assert _calibrate(client, _bench(30.0) | {"failed": 3}).status_code == 422
    assert _calibrate(client, _bench(30.0, model_id="meta-llama/Llama-3.1-8B-Instruct")).status_code == 422
    assert _calibrate(client, {"hello": 1}).status_code == 422


@pytest.mark.parametrize(
    ("fmt", "needle"), [("csv", "gpu_name,gpus"), ("md", "# ServeCheck report"), ("html", "<h1>ServeCheck report</h1>")]
)
def test_reports(client, base_req, fmt, needle):
    r = client.post(f"/api/v1/report?format={fmt}", json=base_req)
    assert r.status_code == 200
    assert needle in r.text
    assert "attachment" in r.headers["content-disposition"]
