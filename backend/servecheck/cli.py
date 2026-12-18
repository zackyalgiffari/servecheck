"""The `servecheck` command line.

servecheck serve [--host 127.0.0.1] [--port 8000] [--open]
servecheck setup [--env-file PATH]
servecheck prices refresh [--provider ID ...]
servecheck prices status
servecheck providers
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import webbrowser
from collections.abc import Collection, Sequence
from getpass import getpass
from pathlib import Path

import httpx

from . import __version__, envfile, log
from .config import ENV_FILES, Settings, get_settings
from .prices import PROVIDERS
from .prices.refresh import USER_AGENT, refresh_all
from .prices.store import PriceStore, ProviderState

LOOPBACK = {"127.0.0.1", "localhost", "::1"}

# Keys `servecheck setup` asks for, with what each one unlocks. AWS uses boto3's own credentials instead.
SECRETS: tuple[tuple[str, str], ...] = (
    ("HF_TOKEN", "Hugging Face token, for gated models such as Llama and Gemma (read access is enough)"),
    ("RUNPOD_API_KEY", "RunPod API key with the catalog:read scope"),
    ("LAMBDA_API_KEY", "Lambda Cloud API key"),
    ("GCP_API_KEY", "Google Cloud API key, in a project with the Cloud Billing API enabled"),
)
KEYED_PROVIDERS = ("runpod", "lambda", "gcp", "aws")


def _print_states(states: dict[str, ProviderState], only: Collection[str] | None = None) -> None:
    print(f"{'provider':10} {'status':9} {'offers':>6}  {'fetched':25}  note")
    for p in PROVIDERS:
        if only is not None and p.id not in only:
            continue
        s = states.get(p.id)
        if s is None:
            print(f"{p.id:10} {'pending':9} {0:6d}  {'-':25}")
            continue
        print(f"{p.id:10} {s.status:9} {len(s.offers):6d}  {s.fetched_at or '-':25}  {s.error or ''}")


def _serve(args: argparse.Namespace) -> int:
    import uvicorn  # noqa: PLC0415 - only needed for this subcommand

    settings = get_settings()
    # Inside a container the server must listen on all interfaces; the port mapping decides who can reach it.
    in_container = Path("/.dockerenv").exists() or Path("/run/.containerenv").exists()
    if args.host not in LOOPBACK and not in_container:
        print(
            f"Warning: listening on {args.host}. ServeCheck has no login, so anyone who can reach this address can "
            "use it, and your API keys pay for its price lookups. Add the address you browse to to "
            "SERVECHECK_ALLOWED_HOSTS.",
            file=sys.stderr,
        )
    if not settings.frontend_dist.is_dir():
        print(
            f"The web UI is not built ({settings.frontend_dist} is missing), so only the API will answer. "
            "Run ./run.sh (or .\\run.ps1), or `bun run build` in frontend/.",
            file=sys.stderr,
        )
    browse_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host  # noqa: S104 - a comparison
    url = f"http://{browse_host}:{args.port}/"
    print(f"ServeCheck is running at {url} (Ctrl+C stops it)", file=sys.stderr)
    if args.open:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    uvicorn.run("servecheck.main:app", host=args.host, port=args.port, log_config=None)
    return 0


def check_hf_token(token: str) -> str:
    """A one-line verdict on a Hugging Face token: "valid", or why not."""
    try:
        r = httpx.get(
            "https://huggingface.co/api/whoami-v2",
            headers={"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT},
            timeout=20,
        )
    except httpx.HTTPError as e:
        return f"could not be checked ({type(e).__name__})"
    if r.status_code == 200:
        return "valid"
    if r.status_code == 401:
        return "rejected by Hugging Face; check the token"
    return f"could not be checked (HTTP {r.status_code})"


def _ask_secret(name: str, description: str, current: str | None) -> str | bool | None:
    """A new value, None to remove the current one, or False to keep it."""
    note = " It is also set in your environment, which takes precedence over .env." if os.environ.get(name) else ""
    print(f"\n{name}: {description}. Currently {'set' if current else 'not set'}.{note}")
    value = getpass(f"{name} (Enter keeps, - removes): ").strip()
    if not value:
        return False
    return None if value == "-" else value


def _setup(args: argparse.Namespace) -> int:
    path = Path(args.env_file).expanduser()
    current = envfile.read(path)
    print(
        f"ServeCheck setup. Your keys are saved in {path}, on this machine only, and each key is sent only to the "
        "provider it belongs to. Every key is optional: Azure, Oracle Cloud and Vast.ai need none."
    )
    changes: dict[str, str | None] = {}
    for name, description in SECRETS:
        answer = _ask_secret(name, description, current.get(name))
        if answer is not False:
            changes[name] = answer if isinstance(answer, str) else None

    aws_on = current.get("SERVECHECK_AWS_ENABLED", "").lower() in ("1", "true", "yes", "on")
    print(
        "\nAWS prices use your existing AWS credentials (~/.aws, AWS_PROFILE or AWS_ACCESS_KEY_ID) and need the aws "
        f"extra (uv sync --extra aws). Currently {'on' if aws_on else 'off'}."
    )
    answer = input("Use AWS prices? [y/n, Enter keeps]: ").strip().lower()
    if answer in ("y", "yes"):
        changes["SERVECHECK_AWS_ENABLED"] = "true"
    elif answer in ("n", "no"):
        changes["SERVECHECK_AWS_ENABLED"] = None

    if changes:
        envfile.update(path, changes)
        print(f"\nSaved {len(changes)} change(s) to {path}.")
    else:
        print("\nNothing changed.")

    settings = Settings(_env_file=(*ENV_FILES, path))
    ok = True
    if settings.hf_token is not None:
        verdict = check_hf_token(settings.hf_token.get_secret_value())
        ok = ok and verdict == "valid"
        print(f"\nHF_TOKEN: {verdict}")
    ready = {p.id for p in PROVIDERS if p.id in KEYED_PROVIDERS and p.missing_requirement(settings) is None}
    if ready:
        print("\nChecking your keys by fetching prices:")
        states = refresh_all(settings, PriceStore(settings.prices_path), PROVIDERS, only=ready)
        _print_states(states, ready)
        ok = ok and all(states[p].status == "ok" for p in ready if p in states)
    print("\nRestart ServeCheck if it is running, so it picks up the new settings.")
    return 0 if ok else 1


def _refresh(args: argparse.Namespace) -> int:
    settings = get_settings()
    known = {p.id for p in PROVIDERS}
    only = set(args.provider) if args.provider else None
    if only and (unknown := only - known):
        print(f"unknown provider(s): {', '.join(sorted(unknown))}; known: {', '.join(sorted(known))}", file=sys.stderr)
        return 2
    states = refresh_all(settings, PriceStore(settings.prices_path), PROVIDERS, only=only)
    _print_states(states)
    print(f"\nsaved to {settings.prices_path}")
    selected = [s for pid, s in states.items() if only is None or pid in only]
    return 0 if any(s.status == "ok" for s in selected) else 1


def _status(_: argparse.Namespace) -> int:
    settings = get_settings()
    store = PriceStore(settings.prices_path)
    _print_states(store.load())
    stale = store.needs_refresh(settings.price_ttl_hours)
    print(f"\n{settings.prices_path}: {'stale or empty' if stale else 'fresh'} (TTL {settings.price_ttl_hours:g} h)")
    return 0


def _providers(_: argparse.Namespace) -> int:
    settings = get_settings()
    for p in PROVIDERS:
        missing = p.missing_requirement(settings)
        state = "disabled" if p.id in settings.disabled_providers else ("needs " + missing if missing else "ready")
        print(f"{p.id:8} {p.name:14} {p.kind:11} {state}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="servecheck", description="Pick the cheapest GPU that meets a TPOT target.")
    ap.add_argument("--version", action="version", version=f"servecheck {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="run ServeCheck (the API and the web UI) on this machine")
    serve.add_argument("--host", default="127.0.0.1", help="address to listen on (default: this machine only)")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--open", action="store_true", help="open ServeCheck in your browser")
    serve.set_defaults(func=_serve)

    setup = sub.add_parser("setup", help="enter your API keys, save them to .env and check them")
    setup.add_argument("--env-file", default=str(ENV_FILES[0]), help="where to save them (default: .env in the repo)")
    setup.set_defaults(func=_setup)

    prices = sub.add_parser("prices", help="manage the GPU price cache")
    prices_sub = prices.add_subparsers(dest="prices_command", required=True)
    refresh = prices_sub.add_parser("refresh", help="fetch prices from the provider APIs now")
    refresh.add_argument("--provider", action="append", metavar="ID", help="only this provider (repeatable)")
    refresh.set_defaults(func=_refresh)
    prices_sub.add_parser("status", help="show what the cache holds").set_defaults(func=_status)

    sub.add_parser("providers", help="list price providers and what each needs").set_defaults(func=_providers)

    args = ap.parse_args(argv)
    settings = get_settings()
    log.configure(settings.log_level, settings.log_json)
    code: int = args.func(args)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
