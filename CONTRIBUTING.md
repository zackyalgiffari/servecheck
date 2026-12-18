# Contributing to ServeCheck

Thanks for helping. Bug reports, provider requests, accuracy findings and code are all welcome.

## Ground rules

- **English only.** Code, comments, docstrings, docs, UI text, commit messages, issues and pull requests are written
  in English, so every contributor can read all of it.
- **No price data in the repository.** Prices are fetched at run time from each provider's API. Test fixtures are
  synthetic and say so in a `_comment` field.
- **Local first.** ServeCheck runs on the user's own machine with the user's own keys. Do not add features that only
  make sense for a shared server (accounts, rate limits, multi-tenant state), and keep it working on macOS, Linux and
  Windows.
- **No secrets anywhere.** API keys come from `.env` or the environment only, as `SecretStr` settings, and must never
  reach a log line, an error message or `/api/v1/meta`.
- **Strict GPU mapping.** A provider's GPU maps to a ServeRoofline key only when it is the same part: same memory,
  bandwidth and interconnect. When in doubt, leave it out and say why in a comment.
- Be kind. This project follows the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up

You need [uv](https://docs.astral.sh/uv/) and [bun](https://bun.sh), and on macOS `brew install libomp`. uv installs
Python 3.12 when it is missing.

```bash
make install     # uv sync --all-extras, bun install
make dev         # API on 127.0.0.1:8420 (auto-reload), UI on http://127.0.0.1:5180
```

On Windows without WSL, use PowerShell: `.\dev.ps1`, and `.\run.ps1` to try the way users run it. For the other
`make` targets, run the commands from the Makefile one at a time, with `;` instead of `&&` on Windows PowerShell 5.1
(for example `cd backend; uv run pytest`).

`make dev` runs `dev.sh`. On WSL with the checkout on a Windows drive (`/mnt/*`), `dev.sh` keeps the virtualenv in
`~/.venvs/serve-check` and `node_modules` in `~/.cache/serve-check`, which are much faster there, and Vite polls for
changes because inotify events do not arrive. Elsewhere this changes nothing you need to know about.

Optional: `pip install pre-commit && pre-commit install` runs the formatters and linters on each commit.

## Before you open a pull request

```bash
make fmt         # ruff format + fix, prettier
make lint        # ruff, mypy --strict, prettier --check, oxlint, tsc
make test        # pytest (coverage must stay at or above 85%) and vitest
```

CI runs the same checks on Linux, macOS and Windows, starts ServeCheck with `run.sh` / `run.ps1` the way a new
user would, and builds the Docker image. Tests must not touch the network: use `httpx.MockTransport`
and fixtures, as `backend/tests/test_providers.py` does. Checks against the real APIs go in `tests/test_live.py`
(`make test-live`), which runs weekly in CI.

If a change could move the estimates (for example, a ServeRoofline upgrade or a change to how rows are built), run
`make eval` and put the before-and-after numbers in the pull request.

## Commits and pull requests

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org): `feat:`, `fix:`, `docs:`,
`test:`, `refactor:`, `chore:`, `ci:`. Keep each pull request to one change, describe what a user will notice, and add
a line to the `Unreleased` section of [CHANGELOG.md](CHANGELOG.md) when they will notice something.

## Adding a price provider

1. Check the provider's terms allow using its prices this way, and that it has an API: ServeCheck does not scrape.
2. Add `backend/servecheck/prices/<id>.py` with a `Provider` subclass. Set `id`, `name`, `kind` (`cloud`, or
   `marketplace` for independent hosts setting their own prices), `docs_url` and `terms_url`. Implement `fetch()`,
   building offers with `self.offer(...)`, which rejects unknown GPU keys and non-positive prices.
3. If it needs a key, add a `SecretStr` setting in `config.py` under the key's usual name, return the variable's name
   from `missing_requirement()`, send the key in a header (never in a URL), and add it to `SECRETS` in `cli.py` so
   `servecheck setup` asks for it.
4. Register it in `prices/__init__.py`.
5. Add `backend/tests/fixtures/prices/<id>.json`, a small synthetic response in the API's real shape, and tests next to
   the others in `test_providers.py`. Cover the mapping, filtering, multi-GPU pricing and pagination.
6. Document it in `docs/providers.md`, the README table, `.env.example` and `docs/configuration.md`.

## Adding a GPU

GPU specs and the estimator live in ServeRoofline, so a new GPU starts there. Once ServeRoofline knows it, add the
provider names that map to it, in each adapter's table.

## Reporting security issues

Please do not open a public issue. See [SECURITY.md](SECURITY.md).

## Releasing (maintainers)

1. Move the `Unreleased` notes in `CHANGELOG.md` under a new `## [x.y.z] - YYYY-MM-DD` heading.
2. Bump `version` in `backend/pyproject.toml` and `frontend/package.json`.
3. Tag `vx.y.z` on `main` and push the tag. The release workflow publishes the multi-arch image to GHCR with an SBOM
   and provenance, and creates the GitHub release from the changelog section.
