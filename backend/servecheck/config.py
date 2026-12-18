"""Runtime settings (from the environment or a .env file) and domain constants."""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
# Read from the repository root whatever the working directory, then from the working directory (which wins).
ENV_FILES = (REPO_ROOT / ".env", Path(".env"))

# The ServeRoofline commit pinned in pyproject.toml; shown in reports so an estimate can be reproduced.
SERVEROOFLINE_COMMIT = "dccf988e24bb4daa0271e5778ddd3bbd10615734"

GPU_COUNTS = (1, 2, 4, 8)

# Used for the conservative margin when the closest test in the paper has no held-out error for the chosen method
# (the model and GPU were in the hybrid's training data).
FALLBACK_ERROR_PCT = 10.0
# Rows at or above this median error, or on AMD GPUs, are flagged as low-confidence.
HIGH_ERROR_PCT = 20.0

SUPPORTED_ARCHITECTURES = (
    "Dense: Llama, Granite, Qwen3, Olmo3, Qwen3.5, Nemotron-H. "
    "MoE: only the built-in Gemma-4-26B-A4B and Qwen3.6-35B-A3B."
)


def default_data_dir() -> Path:
    """Where caches live by default: the platform's usual per-user cache directory."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        return Path(base) / "servecheck" if base else Path.home() / "AppData" / "Local" / "servecheck"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "servecheck"
    xdg = os.environ.get("XDG_CACHE_HOME")
    return (Path(xdg) if xdg else Path.home() / ".cache") / "servecheck"


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


class Settings(BaseSettings):
    """Every setting is read from `SERVECHECK_<NAME>`, except credentials, which use their usual names.

    docs/configuration.md describes each one; .env.example lists them with defaults.
    """

    model_config = SettingsConfigDict(env_prefix="SERVECHECK_", env_file=ENV_FILES, extra="ignore")

    # Storage: the price cache and the Hugging Face config cache live here.
    data_dir: Path = Field(default_factory=default_data_dir)
    frontend_dist: Path = BACKEND_DIR.parent / "frontend" / "dist"

    # Prices
    price_ttl_hours: float = Field(24.0, gt=0)
    refresh_on_start: bool = True
    providers_disabled: str = ""  # comma-separated provider ids, e.g. "vast,aws"
    http_timeout_s: float = Field(30.0, gt=0)
    aws_enabled: bool = False  # opt in: uses the AWS credential chain to call the Price List API
    aws_regions: str = "us-east-1,us-west-2"
    gcp_regions: str = "us-central1,us-east4"

    # Hugging Face config cache
    hf_cache_max_entries: int = Field(500, ge=1)
    hf_cache_ttl_hours: float = Field(24.0 * 7, gt=0)
    hf_negative_ttl_minutes: float = Field(10.0, ge=0)

    # Local server guards
    max_body_bytes: int = Field(1_000_000, ge=1024)
    max_upload_bytes: int = Field(2_000_000, ge=1024)
    # Host headers the server answers. Anything else is refused, which stops DNS rebinding: a web page cannot point
    # its own domain at 127.0.0.1 and talk to ServeCheck through your browser.
    allowed_hosts: str = "localhost,127.0.0.1,::1"

    # Logging
    log_level: str = "INFO"
    log_json: bool = False

    # Credentials, read under their conventional names (no SERVECHECK_ prefix).
    hf_token: SecretStr | None = Field(None, validation_alias="HF_TOKEN")
    runpod_api_key: SecretStr | None = Field(None, validation_alias="RUNPOD_API_KEY")
    lambda_api_key: SecretStr | None = Field(None, validation_alias="LAMBDA_API_KEY")
    gcp_api_key: SecretStr | None = Field(None, validation_alias="GCP_API_KEY")
    # AWS uses boto3's own credential chain (AWS_ACCESS_KEY_ID, AWS_PROFILE, instance roles, ...).

    @property
    def prices_path(self) -> Path:
        return self.data_dir / "prices.json"

    @property
    def hf_cache_dir(self) -> Path:
        return self.data_dir / "hf"

    @property
    def disabled_providers(self) -> set[str]:
        return {p.lower() for p in _csv(self.providers_disabled)}

    @property
    def aws_region_list(self) -> list[str]:
        return _csv(self.aws_regions)

    @property
    def gcp_region_list(self) -> list[str]:
        return _csv(self.gcp_regions)

    @property
    def allowed_host_list(self) -> list[str]:
        return [h.lower().strip("[]") for h in _csv(self.allowed_hosts)]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
