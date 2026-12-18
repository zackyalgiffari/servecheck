"""Check ServeCheck's TPOT estimates against measured runs it was not trained on.

Data: the test split of ServeRoofline-Bench (batches 3-5, CC BY 4.0), read through the Hugging Face datasets-server
JSON API so no parquet reader is needed. The default estimator (ixb) was trained on batches 1 and 2 only, so these
runs are blind to it.

Two numbers per group, as in the paper's Table 6:
- uncalibrated: the estimate ServeCheck shows (ServeRoofline's preferred method, `best_ms`);
- one run: every setup (model, GPU, GPU count, engine, kernels) calibrated by its 1k/1k run at the concurrency
  nearest 8; that run itself is not scored.

Usage (from backend/):  uv run python scripts/eval_bench.py [--refresh]
Success metric from the product brief: median TPOT error under 15%.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

import httpx
import serveroofline as sr

ROWS_URL = "https://datasets-server.huggingface.co/rows"
DATASET = "ymoslem/ServeRoofline-Bench"
CACHE = Path.home() / ".cache" / "servecheck" / "bench_test_runs.json"
SHAPES = {"1k1k": (1024, 1024), "8k1k": (8192, 1024), "1k8k": (1024, 8192)}
GPU_KEYS = {
    "H100 SXM": "h100",
    "MI350X": "mi350x",
    "L4": "l4",
    "RTX 4090": "rtx4090",
    "RTX 5090": "rtx5090",
    "A40": "a40",
    "RTX PRO 4500": "rtxpro4500",
}
TARGET_PCT = 15.0


def fetch_rows(refresh: bool) -> list[dict]:
    if CACHE.is_file() and not refresh:
        return json.loads(CACHE.read_text())
    rows, offset = [], 0
    with httpx.Client(timeout=60, headers={"User-Agent": "ServeCheck-eval/0.1"}) as client:
        while True:
            r = (
                client.get(
                    ROWS_URL,
                    params={"dataset": DATASET, "config": "runs", "split": "test", "offset": offset, "length": 100},
                )
                .raise_for_status()
                .json()
            )
            rows += [x["row"] for x in r["rows"]]
            offset += 100
            if offset >= r["num_rows_total"]:
                break
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(rows))
    return rows


def err_pct(pred: float, meas: float) -> float:
    return abs(pred - meas) / meas * 100


def group_label(r: dict) -> str:
    gpu = r["gpu"] + (f" ({r['kernels']})" if r["kernels"] != "default" else "")
    return f"Batch {r['batch']}: {r['gpus']}x {gpu}, {r['engine']}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--refresh", action="store_true", help="download the runs again")
    args = ap.parse_args()

    runs = [
        r
        for r in fetch_rows(args.refresh)
        if r["run_type"] == "measured" and not r["failed"] and r["shape"] in SHAPES and r["gpu"] in GPU_KEYS
    ]
    setups: dict[tuple, list[dict]] = defaultdict(list)
    for r in runs:
        setups[(r["batch"], r["model_repo"], r["gpu"], r["gpus"], r["engine"], r["kernels"])].append(r)

    uncal: dict[str, list[float]] = defaultdict(list)
    onerun: dict[str, list[float]] = defaultdict(list)
    skipped = 0
    for key, rs in setups.items():
        _, repo, gpu, gpus, engine, _ = key
        model, gkey = sr.load_model(repo), GPU_KEYS[gpu]
        label = group_label(rs[0])
        cal_run = min((r for r in rs if r["shape"] == "1k1k"), key=lambda r: abs(r["concurrency"] - 8), default=None)
        cal = None
        if cal_run is not None:
            cal = sr.calibration(
                {
                    "median_tpot_ms": cal_run["median_tpot_ms"],
                    "max_concurrency": cal_run["concurrency"],
                    "completed": cal_run["requests"],
                    "failed": 0,
                },
                model,
                gkey,
                isl=1024,
                osl=1024,
                gpus=gpus,
                engine=engine,
            )
        for r in rs:
            isl, osl = SHAPES[r["shape"]]
            try:
                est = sr.predict(model, gkey, concurrency=r["concurrency"], isl=isl, osl=osl, gpus=gpus, engine=engine)[
                    0
                ]
                uncal[label].append(err_pct(est.best_ms, r["median_tpot_ms"]))
                if cal is not None and r is not cal_run:
                    c = sr.predict(
                        model,
                        gkey,
                        concurrency=r["concurrency"],
                        isl=isl,
                        osl=osl,
                        gpus=gpus,
                        engine=engine,
                        calibration=cal,
                    )[0]
                    onerun[label].append(err_pct(c.calibrated_ms, r["median_tpot_ms"]))
            except ValueError:
                skipped += 1

    print(f"{'Group':44} {'runs':>5} {'uncalibrated':>13} {'one run':>9}")
    for label in sorted(uncal):
        u, o = uncal[label], onerun.get(label, [])
        print(
            f"{label:44} {len(u):5d} {statistics.median(u):12.1f}% "
            f"{(f'{statistics.median(o):8.1f}%' if o else '       –')}"
        )
    all_u = [e for v in uncal.values() for e in v]
    all_o = [e for v in onerun.values() for e in v]
    nvidia_o = [e for k, v in onerun.items() if "MI350X" not in k for e in v]
    print(
        f"\nAll blind runs: median error {statistics.median(all_u):.1f}% uncalibrated ({len(all_u)} runs), "
        f"{statistics.median(all_o):.1f}% with one run ({len(all_o)} runs); NVIDIA only with one run "
        f"{statistics.median(nvidia_o):.1f}%. Skipped {skipped}."
    )
    ok = statistics.median(all_u) < TARGET_PCT
    print(
        f"Brief's target (< {TARGET_PCT:g}% median): {'met' if ok else 'NOT met'} uncalibrated; "
        f"{'met' if statistics.median(all_o) < TARGET_PCT else 'NOT met'} with one run."
    )
    return 0 if ok else 1  # a failing exit lets the scheduled CI job flag an accuracy regression


if __name__ == "__main__":
    raise SystemExit(main())
