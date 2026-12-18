# Changelog

All notable changes to ServeCheck are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-18

The first public release.

### Added

- TPOT and cost estimates for every ServeRoofline GPU at 1, 2, 4 and 8 GPUs, with a recommendation of the cheapest
  setup that meets a latency target, a conservative mode, and alternatives.
- Models from the built-in list, any Hugging Face repo id (gated ones with `HF_TOKEN`), or an uploaded `config.json`.
- Calibration from one `vllm bench serve` result.
- Report export as Markdown, CSV and a printable HTML page.
- GPU prices fetched at run time from Azure, Oracle Cloud and Vast.ai (no keys needed), and from RunPod, Lambda,
  Google Cloud and AWS when configured. Prices are cached on disk, refreshed on a schedule, and kept when a provider
  fails. The `servecheck prices refresh|status` and `servecheck providers` commands manage them.
- A price sources panel in the UI showing each provider's status.
- Versioned API under `/api/v1`, a `/api/health` check, and OpenAPI docs at `/api/docs`.
- Runs on your own machine with your own keys: `./run.sh` (macOS, Linux, WSL) or `.\run.ps1` (Windows) installs,
  builds and opens ServeCheck; `servecheck setup` saves your keys to `.env` and checks each one.
- A Refresh prices button, and guards for a local server: Host and Origin checks against DNS rebinding and
  cross-site requests, request size limits, and security headers.
- A multi-arch container image with a health check and a `/data` volume, and a Compose file.

### Requirements

- From source: git, uv and bun. On macOS, also the OpenMP runtime (`brew install libomp`), which the pinned
  XGBoost build loads from Homebrew; `run.sh` checks for it.
- With Docker: Docker with Compose. Images are built for `linux/amd64` and `linux/arm64`.

[Unreleased]: https://github.com/zackyalgiffari/servecheck/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/zackyalgiffari/servecheck/releases/tag/v0.1.0
