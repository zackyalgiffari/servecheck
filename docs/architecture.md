# Architecture

ServeCheck is one Python process (a FastAPI app) that each user runs on their own machine. It serves a JSON API and
the built React UI on `127.0.0.1`. It has no database and no accounts: the only state is the user's `.env`, a price
cache, and a Hugging Face config cache on disk.

```
 browser ──► FastAPI (servecheck.main)
              │  middleware: Host and Origin check → body limit → security headers
              │
              ├─ /api/v1/estimate ─► models.resolve ─► estimator.build_rows ─► recommend.choose ─► JSON
              │                        │                   │      ▲
              │                        │ HF config cache   │      └─ PriceStore.book()  (pricing.PriceBook)
              │                        ▼                   ▼
              │                   huggingface.co      ServeRoofline (sr.predict, per GPU × count)
              │
              ├─ /api/v1/report  ─► same as estimate ─► report.to_csv | to_markdown | to_html
              ├─ /api/v1/calibration ─► sr.calibration(vllm bench result)
              ├─ /api/v1/prices/refresh ─► refresh_all (the Refresh prices button)
              ├─ /api/v1/meta, /api/health
              └─ /  ─► frontend/dist (static)

 lifespan task ─► every 15 min: prices older than the TTL? ─► refresh_all ─► provider adapters (parallel)
                                                                     └─► PriceStore.save (prices.json)
```

## A request

1. `models.resolve` turns the input into a ServeRoofline model: a built-in name, a Hugging Face repo id, or an
   uploaded `config.json`. For repo ids it fetches `config.json` (and `hf_quant_config.json` when present) itself,
   with `HF_TOKEN` if set, and caches them on disk. ServeRoofline then reads the cached folder.
2. `estimator.build_rows` calls `sr.predict` for every GPU at 1, 2, 4 and 8 GPUs, and prices each setup with
   `PriceBook.quote`: an offer with exactly that GPU count when one exists, otherwise the cheapest per-GPU price times
   the count, flagged as a share of a larger instance.
3. `recommend.choose` keeps the setups that start, hold every request at once, meet the target (with the error margin
   in conservative mode) and can be rented at that GPU count, then sorts them by cost per million tokens.

A full estimate takes well under a second, almost all of it inside ServeRoofline.

## Prices

- `prices/<provider>.py` adapters turn each API's answer into `Offer`s. `Provider.offer()` validates every one: the GPU
  key must be a ServeRoofline GPU and the price positive.
- `prices/refresh.py` runs the adapters in parallel. A provider that fails keeps its last good offers; one without its
  key is skipped; one in `SERVECHECK_PROVIDERS_DISABLED` is dropped. Error messages are reduced to a status and host,
  and secrets are masked, before they are stored.
- `prices/store.py` keeps everything in one JSON file, written atomically (temp file and rename). Readers reload it
  when its modification time changes, so a `servecheck prices refresh` or `servecheck setup` run from a terminal
  reaches a running server. A lock file (`flock` on POSIX, `msvcrt.locking` on Windows) stops two processes from
  refreshing at once.
- The lifespan task in `main.py` refreshes in the background, so ServeCheck answers at once; the UI shows that prices
  are loading until they arrive.

## Settings and keys

`config.Settings` reads `.env` from the repository folder, then from the current folder, then the environment.
`servecheck setup` (`cli.py`) edits that `.env` with `envfile.py`, which keeps comments and other lines, and makes the
file readable only by its owner. It then checks each key by running `refresh_all` for the providers that use one.

## Local server guards

ServeCheck binds to `127.0.0.1` and has no login, so `middleware.HostCheck` refuses requests whose `Host` is not an
allowed name (DNS rebinding), and writes whose `Origin` is another site (cross-site requests from pages you visit).
`BodyLimit` caps request size and `SecurityHeaders` sets a strict Content-Security-Policy for the UI.

## Frontend

Vite, React 19 and TypeScript, with Tailwind v4 and shadcn/ui components. TanStack Query talks to the API; the form
uses react-hook-form with a zod schema; the results table is TanStack Table; the chart is Recharts, loaded lazily.
In production the API serves the built files, so the UI calls the API on the same origin.

## Where ServeCheck ends and ServeRoofline begins

ServeRoofline owns the GPU specs, the model parsing, the latency estimate, the reference error table and calibration.
ServeCheck adds the model resolution for gated and uploaded configs, prices, cost math, the recommendation rule, the
reports, and the UI. ServeRoofline is pinned to one commit; see [upgrading-serveroofline.md](upgrading-serveroofline.md).
