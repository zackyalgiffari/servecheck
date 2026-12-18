"""Resolve the user's model input into a ServeRoofline model, once per request.

ServeRoofline reads a Hugging Face `config.json` without a token, so gated models (Llama, Gemma) fail there.
ServeCheck fetches the config itself, with `HF_TOKEN` when set, caches it on disk, and hands ServeRoofline the
cached folder, from which it also reads `hf_quant_config.json`.

The disk cache is bounded (`SERVECHECK_HF_CACHE_MAX_ENTRIES`, least recently used out first) and entries expire
after `SERVECHECK_HF_CACHE_TTL_HOURS`. Repos that are missing or gated are remembered for
`SERVECHECK_HF_NEGATIVE_TTL_MINUTES`, so repeated requests for them do not reach Hugging Face.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import serveroofline as sr
from serveroofline import api as sr_api

from .config import SUPPORTED_ARCHITECTURES, get_settings

_REPO_PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,95}")
HF_BASE = "https://huggingface.co"


class ModelError(ValueError):
    """The model cannot be resolved or is not supported; the message is shown to the user."""


@dataclass(frozen=True)
class ResolvedModel:
    model: Any  # serveroofline.api.Model (untyped upstream)
    ref: str | dict[str, Any]  # what to pass to sr.calibration, so its served-model name check still runs
    label: str  # shown in the UI and reports
    source: str  # "builtin" | "huggingface" | "upload"

    @property
    def name(self) -> str:
        return str(self.model.name)

    @property
    def precision(self) -> str:
        return str(self.model.precision)


def builtin_models() -> list[dict[str, Any]]:
    return [
        {
            "repo": repo,
            "name": m.name,
            "precision": m.precision,
            "vision": m.vision or m.name in sr_api.VISION_MODELS,
            "in_training": m.in_training,
        }
        for repo, m in sr_api.KNOWN.items()
    ]


def _builtin(repo: str) -> str | None:
    known = {k.lower(): k for k in sr_api.KNOWN}
    return known.get(repo.strip().lower())


def _split_repo(repo: str) -> tuple[str, str]:
    parts = repo.strip().split("/")
    if len(parts) != 2 or not all(_REPO_PART.fullmatch(p) for p in parts):
        raise ModelError(f"{repo!r} is not a Hugging Face repo id such as Qwen/Qwen3-8B")
    return parts[0], parts[1]


class _NotAvailable(ModelError):
    """A missing, gated or private repo: worth remembering for a while."""


def _fetch(client: httpx.Client, repo: str, filename: str) -> dict[str, Any] | None:
    url = f"{HF_BASE}/{repo}/resolve/main/{filename}"
    try:
        r = client.get(url)
    except httpx.HTTPError as e:
        raise ModelError(
            f"could not reach huggingface.co for {repo} ({e.__class__.__name__}); upload its config.json instead"
        ) from None
    if r.status_code == 404:
        return None
    if r.status_code in (401, 403):
        # Hugging Face answers 401 for repos that do not exist, too.
        raise _NotAvailable(
            f"{repo} was not found on Hugging Face, or it is gated or private. Check the repo id; "
            "for a gated model, add your HF_TOKEN (servecheck setup) or upload its config.json"
        )
    if r.status_code >= 400:
        raise ModelError(f"huggingface.co returned HTTP {r.status_code} for {repo}/{filename}")
    try:
        data = r.json()
    except json.JSONDecodeError:
        raise ModelError(f"{repo}/{filename} is not JSON") from None
    if not isinstance(data, dict):
        raise ModelError(f"{repo}/{filename} is not a JSON object")
    return data


class _NegativeCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, tuple[float, str]] = {}

    def get(self, repo: str) -> str | None:
        with self._lock:
            hit = self._entries.get(repo.lower())
            if hit and hit[0] > time.monotonic():
                return hit[1]
            self._entries.pop(repo.lower(), None)
            return None

    def put(self, repo: str, message: str, ttl_s: float) -> None:
        if ttl_s <= 0:
            return
        with self._lock:
            if len(self._entries) > 10_000:  # a crude bound against floods of random ids
                self._entries.clear()
            self._entries[repo.lower()] = (time.monotonic() + ttl_s, message)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


_negative = _NegativeCache()


def _http_client(headers: dict[str, str]) -> httpx.Client:
    """The client for huggingface.co; tests replace it with one on an httpx.MockTransport."""
    return httpx.Client(timeout=20, headers=headers, follow_redirects=True)


_prune_lock = threading.Lock()


def _prune(cache_dir: Path, max_entries: int) -> None:
    """Remove the least recently used entries beyond `max_entries` (use refreshes a config's mtime)."""
    with _prune_lock:
        entries = [p.parent for p in cache_dir.glob("*/*/config.json")]
        if len(entries) <= max_entries:
            return
        entries.sort(key=lambda d: (d / "config.json").stat().st_mtime)
        for d in entries[: len(entries) - max_entries]:
            shutil.rmtree(d, ignore_errors=True)


def _cached_config_dir(repo: str) -> Path:
    settings = get_settings()
    org, name = _split_repo(repo)
    # The folder is named after the model, since ServeRoofline names a config.json by its parent folder.
    folder = settings.hf_cache_dir / org / name
    config_path = folder / "config.json"
    fresh = config_path.is_file() and time.time() - config_path.stat().st_mtime < settings.hf_cache_ttl_hours * 3600
    if fresh:
        os.utime(config_path)  # mark as recently used
        return folder
    if message := _negative.get(repo):
        raise ModelError(message)

    headers = {"User-Agent": "ServeCheck"}
    if settings.hf_token is not None:
        headers["Authorization"] = f"Bearer {settings.hf_token.get_secret_value()}"
    try:
        with _http_client(headers) as client:
            config = _fetch(client, f"{org}/{name}", "config.json")
            if config is None:
                raise _NotAvailable(f"{org}/{name} has no config.json on Hugging Face; check the repo id")
            quant = _fetch(client, f"{org}/{name}", "hf_quant_config.json")
    except _NotAvailable as e:
        _negative.put(repo, str(e), settings.hf_negative_ttl_minutes * 60)
        raise
    except ModelError:
        if config_path.is_file():  # an expired entry still beats a network error
            return folder
        raise
    folder.mkdir(parents=True, exist_ok=True)
    if quant is not None:
        (folder / "hf_quant_config.json").write_text(json.dumps(quant))
    # Written last: its presence marks a complete cache entry.
    config_path.write_text(json.dumps(config))
    _prune(settings.hf_cache_dir, settings.hf_cache_max_entries)
    return folder


def _load(ref: str | dict[str, Any]) -> Any:
    try:
        return sr.load_model(ref)
    except (ValueError, KeyError, TypeError, NotImplementedError) as e:
        raise ModelError(f"{e}. Supported: {SUPPORTED_ARCHITECTURES}") from None


def resolve(repo: str | None = None, config: dict[str, Any] | None = None) -> ResolvedModel:
    """A built-in model or Hugging Face repo id (`repo`), or an uploaded config.json (`config`)."""
    if config is not None:
        if not isinstance(config, dict) or "architectures" not in config:
            raise ModelError("the uploaded file is not a Hugging Face config.json (no 'architectures' field)")
        m = _load(config)
        return ResolvedModel(m, config, str(m.name), "upload")
    if not repo or not repo.strip():
        raise ModelError("give a model: a built-in name, a Hugging Face repo id, or a config.json")
    if key := _builtin(repo):
        return ResolvedModel(_load(key), key, key, "builtin")
    folder = _cached_config_dir(repo)
    return ResolvedModel(_load(str(folder)), str(folder), repo.strip(), "huggingface")
