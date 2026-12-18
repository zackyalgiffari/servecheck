# Configuration

Every setting is optional. ServeCheck reads them, from lowest to highest precedence, from:

1. `.env` in the repository folder, whichever folder you start ServeCheck from;
2. `.env` in the current folder;
3. environment variables.

Settings use the `SERVECHECK_` prefix; keys use their usual names. `servecheck setup` writes the keys for you
([running locally](running-locally.md#your-keys)), and [`.env.example`](../.env.example) lists everything, ready to
copy. Restart ServeCheck after a change.

## Your keys

| Variable | Used for |
|---|---|
| `HF_TOKEN` | Fetching `config.json` of gated or private Hugging Face models. A read-only token is enough. |
| `RUNPOD_API_KEY` | RunPod prices. The key needs the `catalog:read` scope. |
| `LAMBDA_API_KEY` | Lambda prices. |
| `GCP_API_KEY` | Google Cloud prices. Create an API key in a project with the Cloud Billing API enabled. |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_PROFILE`, … | AWS prices, through boto3's usual credential chain. The identity needs `pricing:GetProducts`. Only used when `SERVECHECK_AWS_ENABLED=true`. |

## Prices

| Variable | Default | Meaning |
|---|---|---|
| `SERVECHECK_PRICE_TTL_HOURS` | `24` | Prices older than this are fetched again. |
| `SERVECHECK_REFRESH_ON_START` | `true` | Fetch in the background when ServeCheck starts (if the cache is older than the TTL), then check every 15 minutes. With `false`, prices change only when you press Refresh prices or run `servecheck prices refresh`. |
| `SERVECHECK_PROVIDERS_DISABLED` | empty | Comma-separated provider ids to skip: `azure`, `oci`, `vast`, `runpod`, `lambda`, `gcp`, `aws`. Their cached prices are dropped. |
| `SERVECHECK_AWS_ENABLED` | `false` | Query the AWS Price List API. Needs the `aws` extra (`docker build --build-arg EXTRAS=aws`, or `uv sync --extra aws`). |
| `SERVECHECK_AWS_REGIONS` | `us-east-1,us-west-2` | AWS regions to price; the cheapest wins per instance type. |
| `SERVECHECK_GCP_REGIONS` | `us-central1,us-east4` | Google Cloud regions to price; the cheapest wins per machine type. |
| `SERVECHECK_HTTP_TIMEOUT_S` | `30` | Timeout for each provider request. |

## Storage

| Variable | Default | Meaning |
|---|---|---|
| `SERVECHECK_DATA_DIR` | your user cache folder: `~/.cache/servecheck` (Linux, or `$XDG_CACHE_HOME/servecheck`), `~/Library/Caches/servecheck` (macOS), `%LOCALAPPDATA%\servecheck` (Windows), `/data` (Docker) | Holds `prices.json` and the Hugging Face config cache (`hf/`). |
| `SERVECHECK_FRONTEND_DIST` | `frontend/dist` next to the backend | The built UI. The API serves it at `/` when the folder exists. |
| `SERVECHECK_HF_CACHE_MAX_ENTRIES` | `500` | Model configs kept on disk; the least recently used go first. |
| `SERVECHECK_HF_CACHE_TTL_HOURS` | `168` | A cached config older than this is fetched again (the old copy is used if Hugging Face cannot be reached). |
| `SERVECHECK_HF_NEGATIVE_TTL_MINUTES` | `10` | How long a missing or gated repo is remembered, so repeated requests for it do not reach Hugging Face. |

## Local server

| Variable | Default | Meaning |
|---|---|---|
| `PORT` | `8000` | Port inside the Docker image. Outside Docker, use `./run.sh --port` or `servecheck serve --port`. |
| `SERVECHECK_ALLOWED_HOSTS` | `localhost,127.0.0.1,::1` | Host names ServeCheck answers. Requests addressed to any other name are refused, and so are writes sent from other web sites; this blocks DNS-rebinding and cross-site attacks from pages you visit. Add a name only if you open ServeCheck to your network on purpose; `*` turns the check off. |
| `SERVECHECK_MAX_BODY_BYTES` | `1000000` | Largest request body; larger ones get `413`. |
| `SERVECHECK_MAX_UPLOAD_BYTES` | `2000000` | Largest calibration upload. |

## Logging

| Variable | Default | Meaning |
|---|---|---|
| `SERVECHECK_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. |
| `SERVECHECK_LOG_JSON` | `false` | One JSON object per line, for log collectors. |
