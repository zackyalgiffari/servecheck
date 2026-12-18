# Running ServeCheck on your machine

ServeCheck is a tool you run yourself, on your own computer, with your own API keys. There is no hosted version.
This page covers both ways to run it, where things are kept, updating, and what to do when something goes wrong.

## From source

You need three tools:

- [git](https://git-scm.com/downloads), because ServeRoofline is installed from GitHub;
- [uv](https://docs.astral.sh/uv/getting-started/installation/), which also installs Python 3.12 if you lack it;
- [bun](https://bun.sh/docs/installation), to build the web UI.

On macOS you also need the OpenMP runtime, which XGBoost (part of the estimator) loads from Homebrew:
`brew install libomp`. `run.sh` checks for it and stops with that hint when it is missing.

### macOS, Linux and WSL

```bash
git clone https://github.com/zackyalgiffari/servecheck.git
cd servecheck
./run.sh
```

### Windows (PowerShell)

```powershell
git clone https://github.com/zackyalgiffari/servecheck.git
cd servecheck
.\run.ps1
```

If PowerShell says running scripts is disabled, run it once with
`powershell -ExecutionPolicy Bypass -File .\run.ps1`, or allow your own scripts with
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### What the script does

1. Checks that git, uv and bun are installed, and says where to get any that are missing.
2. On the first run (or with `--rebuild` / `-Rebuild`), installs the frontend dependencies and builds the web UI.
3. Installs the backend into `backend/.venv` (once; later runs only check it), with a Python 3.12 that uv downloads
   for itself. The Python already on your machine is never used, so an old, pre-release or broken install cannot
   get in the way.
4. Starts ServeCheck on http://127.0.0.1:8000 and opens it in your browser.

Options: `--port 8080` / `-Port 8080`, `--no-browser` / `-NoBrowser`, `--rebuild` / `-Rebuild`.

## With Docker

```bash
git clone https://github.com/zackyalgiffari/servecheck.git
cd servecheck
cp .env.example .env        # optional: your keys
docker compose up -d
```

Open http://127.0.0.1:8000. The port is published on `127.0.0.1` only, so other machines cannot reach it.

- `docker compose logs -f` shows the log; `docker compose down` stops it.
- Prices and model configs live in the `servecheck-data` volume.
- Check your keys after editing `.env`: `docker compose up -d` (to reload it), then
  `docker compose exec servecheck servecheck prices refresh`.
- For AWS prices, build the image with boto3 (`docker compose build --build-arg EXTRAS=aws`), set
  `SERVECHECK_AWS_ENABLED=true` in `.env`, and uncomment the `~/.aws` mount in `docker-compose.yml`.

## Your keys

Run `make setup` (or `cd backend` then `uv run servecheck setup`). For each key it shows whether one is set, asks for
a new value with hidden input (Enter keeps the current one, `-` removes it), saves `.env` in the repository folder, and
then checks every key against its provider. Restart ServeCheck afterwards.

You can also edit `.env` by hand; [`.env.example`](../.env.example) lists every setting. ServeCheck reads `.env` from
the repository folder whichever folder you start it from. A `.env` in the current folder, and real environment
variables, take precedence over it.

| Provider | What you need |
|---|---|
| Azure, Oracle Cloud, Vast.ai | Nothing |
| RunPod | An API key with the `catalog:read` scope, as `RUNPOD_API_KEY` |
| Lambda | An API key, as `LAMBDA_API_KEY` |
| Google Cloud | An API key in a project with the Cloud Billing API enabled, as `GCP_API_KEY` |
| AWS | `SERVECHECK_AWS_ENABLED=true`, the `aws` extra (`cd backend && uv sync --extra aws`), and AWS credentials allowed `pricing:GetProducts` |
| Gated Hugging Face models | A read-only token, as `HF_TOKEN` |

## Where things are kept

| What | Where |
|---|---|
| Your keys and settings | `.env` in the repository folder (ignored by git) |
| Price cache and model configs | Linux: `~/.cache/servecheck` (or `$XDG_CACHE_HOME/servecheck`); macOS: `~/Library/Caches/servecheck`; Windows: `%LOCALAPPDATA%\servecheck`; Docker: the `servecheck-data` volume |
| Python environment | `backend/.venv` |

Set `SERVECHECK_DATA_DIR` to keep the cache somewhere else. Deleting the cache folder is safe; ServeCheck fetches
again.

## Updating

```bash
git pull
./run.sh --rebuild        # Windows: .\run.ps1 -Rebuild
```

With Docker: `docker compose pull && docker compose up -d`.

## Command line

All from the `backend` folder, with `uv run` in front:

| Command | What it does |
|---|---|
| `servecheck serve [--port N] [--open]` | Run ServeCheck (what `run.sh` starts) |
| `servecheck setup` | Enter and check your keys |
| `servecheck providers` | List providers and what each one still needs |
| `servecheck prices refresh [--provider ID]` | Fetch prices now and show each provider's result |
| `servecheck prices status` | Show what the price cache holds |

## Troubleshooting

- **"ServeCheck needs bun" (or uv, git).** Install it from the link printed, open a new terminal, and run the script
  again.
- **macOS: "XGBoost Library (libxgboost.dylib) could not be loaded"** or **"needs the OpenMP runtime".** Run
  `brew install libomp`, then start ServeCheck again.
- **Port 8000 is in use.** `./run.sh --port 8080` (or `.\run.ps1 -Port 8080`), or `ports: ["127.0.0.1:8080:8000"]` in
  `docker-compose.yml`.
- **"Unknown host".** Open ServeCheck at `http://127.0.0.1:8000` or `http://localhost:8000`. Other names are refused
  on purpose (see [SECURITY.md](../SECURITY.md)).
- **A provider shows "failed".** Open the price sources panel in the header to see the reason, such as
  `HTTP 401 from api.runpod.io` for a rejected key. Fix the key with `servecheck setup`, restart, and press Refresh
  prices.
- **No prices at all.** ServeCheck needs internet access to the provider APIs. Behind a corporate proxy, set
  `HTTPS_PROXY` before starting it.
- **A gated model is refused.** Add your `HF_TOKEN`, and accept the model's license on Hugging Face with the same
  account. Or upload the model's `config.json` in the form instead.
- **The UI looks out of date after `git pull`.** Run with `--rebuild` / `-Rebuild`.

## Opening it to your network

ServeCheck has no login. It listens on `127.0.0.1` and answers only requests addressed to `localhost` or
`127.0.0.1`. If you deliberately want another device to use it, run `servecheck serve --host 0.0.0.0` and add the name
or address you will browse to to `SERVECHECK_ALLOWED_HOSTS`. Anyone who can reach it can then use it, and lookups
are paid with your keys' quotas.
