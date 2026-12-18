# ServeCheck

[![CI](https://github.com/zackyalgiffari/servecheck/actions/workflows/ci.yml/badge.svg)](https://github.com/zackyalgiffari/servecheck/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Image](https://img.shields.io/badge/image-ghcr.io%2Fzackyalgiffari%2Fservecheck-informational)](https://github.com/zackyalgiffari/servecheck/pkgs/container/servecheck)

Pick the cheapest GPU that serves your open-weight LLM fast enough.

You give a model, a latency target (time per output token, TPOT), and how many requests run at once. ServeCheck
estimates the TPOT for every GPU × GPU count (1, 2, 4, 8) and prices each setup with current on-demand rates, fetched
from the GPU providers' own APIs. It then recommends the cheapest setup that meets the target.

![Demo: the pointer sets a 30 ms latency target for Qwen3-8B and starts the search. ServeCheck recommends one RTX 5090, the chart's tooltip shows that setup's speed and price, and the first row of the table of every setup opens to show how its estimate was made](docs/demo.gif)

*The prices in this demo are made up. When you run ServeCheck, it shows current prices from the providers.*

- **No benchmarks needed to start.** Estimates take under a second for all 18 GPUs × 4 GPU counts.
- **One short run makes it sharper.** Upload a `vllm bench serve` result from the GPU you plan to rent to calibrate
  that setup.
- **Reports you can share.** Export Markdown, CSV, or a printable page (save as PDF).

Estimates come from [ServeRoofline](https://github.com/ymoslem/ServeRoofline), the code of *Estimating LLM Serving
Latency Near and Beyond the Training Data* ([arXiv 2612.25078](https://arxiv.org/abs/2612.25078)). It combines a
roofline bound from public GPU specs with a correction learned from InferenceX and the authors' own runs.

## Run it on your machine

ServeCheck runs on your own computer, with your own API keys. Nothing is hosted for you, and your keys never leave
your machine except to reach the provider they belong to. Pick one of two ways:

### From source (macOS, Linux, WSL, Windows)

You need [git](https://git-scm.com/downloads), [uv](https://docs.astral.sh/uv/getting-started/installation/) and
[bun](https://bun.sh/docs/installation). On macOS, also the OpenMP runtime: `brew install libomp`.

```bash
git clone https://github.com/zackyalgiffari/servecheck.git
cd servecheck
./run.sh                 # Windows PowerShell: .\run.ps1
```

The first run installs Python 3.12 and the dependencies and builds the web UI, which takes a few minutes. Later runs
start in seconds. ServeCheck opens at http://127.0.0.1:8000; Ctrl+C stops it.

### With Docker

You need [Docker](https://docs.docker.com/get-docker/) with Compose.

```bash
git clone https://github.com/zackyalgiffari/servecheck.git
cd servecheck
cp .env.example .env     # add your keys here (optional)
docker compose up -d     # http://127.0.0.1:8000
```

This uses the prebuilt image from GHCR, or builds it if you add `--build`. Prices and model configs are kept in a
Docker volume across restarts.

## Bring your own keys

Azure, Oracle Cloud and Vast.ai prices need no key, so ServeCheck works as soon as it starts. To add more providers,
or gated models such as Llama, give it your own keys:

```bash
make setup               # or: cd backend && uv run servecheck setup
```

`setup` asks for each key (input is hidden), saves it to `.env` in the repository folder, readable only by you, and
checks each one against its provider straight away. Restart ServeCheck afterwards. With Docker, edit `.env` yourself,
then run `docker compose up -d` again.

| Key | What it adds |
|---|---|
| `HF_TOKEN` | Gated and private Hugging Face models (a read-only token is enough) |
| `RUNPOD_API_KEY` | RunPod prices |
| `LAMBDA_API_KEY` | Lambda prices |
| `GCP_API_KEY` | Google Cloud prices |
| `SERVECHECK_AWS_ENABLED=true` | AWS prices, with the AWS credentials you already have (`~/.aws`) |

`.env` is in `.gitignore`. Keys are sent in request headers, only to their provider, and are masked in every log line
and error message. See [SECURITY.md](SECURITY.md).

ServeCheck keeps its price cache and the model configs it downloads in your user cache folder: `~/.cache/servecheck`
on Linux, `~/Library/Caches/servecheck` on macOS, `%LOCALAPPDATA%\servecheck` on Windows. Prices are refreshed when
they are older than a day, or when you press Refresh prices in the price sources panel.

To update: `git pull` and run `./run.sh --rebuild` (or `.\run.ps1 -Rebuild`), or `docker compose pull && docker compose
up -d`. [docs/running-locally.md](docs/running-locally.md) has more, including troubleshooting.

## Price providers

Prices are fetched from each provider's API by your copy of ServeCheck, cached on your disk, and refreshed every 24
hours. This repository holds no price data. A provider that fails keeps its last good prices, and the UI shows the
state of each one.

| Provider | Needs | Kind | GPUs priced |
|---|---|---|---|
| Azure | nothing | cloud | H100, H200, A100, MI300X (8-GPU VMs) |
| Oracle Cloud | nothing | cloud | H100, H200, B200, B300, A100, L40S, MI300X, MI355X (bare metal) |
| Vast.ai | nothing | marketplace | H100, H200, B200, B300, A100, RTX PRO 6000, RTX PRO 4500, RTX A6000, L40S, A40, L4, RTX 4090, RTX 5090 |
| RunPod | `RUNPOD_API_KEY` | cloud and marketplace | H100, H200, B200, B300, A100, RTX PRO 6000, RTX PRO 4500, RTX A6000, L40S, A40, L4, RTX 4090, RTX 5090, MI300X, MI350X |
| Lambda | `LAMBDA_API_KEY` | cloud | H100, H200, B200, A100, RTX A6000 |
| Google Cloud | `GCP_API_KEY` | cloud | H100, A100, L4 |
| AWS | `SERVECHECK_AWS_ENABLED=true`, your AWS credentials, the `aws` extra | cloud | H100, H200, B200, A100, L40S, L4 |

GPU names map to ServeRoofline's specs strictly: only H100 **SXM** is priced as `h100`, for example, while PCIe and NVL
variants are left out instead of being priced as the wrong GPU. Marketplace prices are the 25th percentile of current
listings, not the cheapest one. [docs/providers.md](docs/providers.md) has the details for each provider.

## How the recommendation works

1. ServeRoofline gives the median TPOT and how many requests the KV cache holds (`running`) for each setup.
2. Throughput is `min(concurrency, running) / TPOT`. ServeRoofline's TPOT already includes the prefill work of
   arriving requests, so this is the steady-state output rate.
3. Cost per million output tokens is `price per hour / (throughput × 3600) × 10⁶`. This assumes the server is kept
   busy.
4. In conservative mode (on by default), each TPOT is raised by the median error of the paper's closest test before
   it is compared with the target.
5. A setup qualifies only if all of these hold:
   - it starts;
   - it holds every request at once, with no queueing;
   - it meets the target;
   - a provider rents that exact GPU count. Setups priced as a share of a larger instance show in the table, but are
     recommended only if you switch that on.
6. The cheapest qualifying setup is recommended, followed by the next three.

## Calibration

Run this on the GPU you plan to rent (the settings ServeRoofline's tests use), then upload `run.json` in the UI:

```bash
vllm serve MODEL --no-enable-prefix-caching --gpu-memory-utilization 0.9 --max-num-seqs 1024 \
  --max-num-batched-tokens 8192 --tensor-parallel-size N
vllm bench serve --model MODEL --dataset-name random --ignore-eos --random-input-len 922 --random-output-len 922 \
  --random-range-ratio 0.111 --max-concurrency 8 --num-prompts 72 --save-result --result-filename run.json
```

## Accuracy

`backend/scripts/eval_bench.py` scores the estimates against 259 measured runs from the test split of
[ServeRoofline-Bench](https://hf.co/datasets/ymoslem/ServeRoofline-Bench), which the default estimator never saw.

| | Median TPOT error |
|---|---|
| Uncalibrated, all runs | 11.5% |
| One calibration run, all runs | 8.1% |
| One calibration run, NVIDIA only | 5.8% |
| AMD MI350X, with or without a run | 20–28% |

AMD estimates are much less reliable, and rows on AMD GPUs carry a warning. Calibration can also make setups that
were already in the training data worse. [docs/accuracy.md](docs/accuracy.md) explains the method and both caveats.

## Limits

These come from ServeRoofline and the paper:

- Dense models only from Llama, Granite, Qwen3, Olmo3, Qwen3.5 and Nemotron-H configs. Mixture-of-experts models only
  for the two built-ins (Gemma-4-26B-A4B, Qwen3.6-35B-A3B). Mistral and Qwen2 configs are refused.
- BF16 or FP8 weights, vLLM or SGLang, one node with tensor parallelism up to 8, BF16 KV cache.
- Single-turn random prompts with prefix caching off. Real traffic with shared prefixes will be faster.
- Median TPOT only: no time to first token and no tail latency.
- Gated models need your `HF_TOKEN` (see Bring your own keys), or an uploaded `config.json`.

Not in scope: running benchmarks in the cloud for you, tuning the serving engine, and multi-node serving.

## Development

Requirements: [uv](https://docs.astral.sh/uv/) and [bun](https://bun.sh), plus `brew install libomp` on macOS. Python
3.12 is used, because ServeRoofline pins exact versions of scipy and xgboost.

```bash
make install     # backend and frontend dependencies
make dev         # API on 127.0.0.1:8420 with auto-reload, UI on http://127.0.0.1:5180 (Windows: .\dev.ps1)
make lint test   # what CI runs
make help        # everything else
```

The API is documented at http://127.0.0.1:8000/api/docs while ServeCheck runs. [CONTRIBUTING.md](CONTRIBUTING.md) explains the workflow,
and [docs/architecture.md](docs/architecture.md) how the pieces fit.

## Credits

- ServeRoofline, its estimators and ServeRoofline-Bench: Yasmin Moslem and John D. Kelleher (Apache-2.0 / CC BY 4.0).
- Benchmark data behind the learned correction: [InferenceX](https://inferencex.com) by SemiAnalysis.

## License

[Apache-2.0](LICENSE). See [NOTICE](NOTICE) for third-party attributions.
