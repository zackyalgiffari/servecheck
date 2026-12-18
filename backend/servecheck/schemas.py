"""Request and response models of the HTTP API."""

from __future__ import annotations

from typing import Any, Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator

from .config import GPU_COUNTS

Status = Literal["ok", "may_not_start", "not_fit", "invalid_split", "error"]
Method = Literal["calibrated", "hybrid", "roofline"]


class ModelInput(BaseModel):
    repo: str | None = Field(None, description="Built-in model or Hugging Face repo id, e.g. Qwen/Qwen3-8B")
    config: dict[str, Any] | None = Field(None, description="An uploaded config.json")

    @model_validator(mode="after")
    def _one(self) -> Self:
        if (self.repo is None) == (self.config is None):
            raise ValueError("give exactly one of repo or config")
        return self


class CalibrationData(BaseModel):
    """ServeRoofline's Calibration, round-tripped through the client so the server stays stateless."""

    model: str
    gpu: str
    gpus: int
    precision: str
    engine: str
    isl: int
    osl: int
    concurrency: int
    measured_ms: float = Field(gt=0)
    roofline_ms: float = Field(gt=0)
    gpu_key: str = ""


class CalibrationOut(CalibrationData):
    factor: float
    gpu_name: str


class EstimateRequest(BaseModel):
    model: ModelInput
    precision: Literal["bf16", "fp8"] | None = None
    engine: Literal["vllm", "sglang"] = "vllm"
    isl: int = Field(1024, ge=1, le=131072)
    osl: int = Field(1024, ge=1, le=131072)
    concurrency: int = Field(8, ge=1, le=1024)
    target_tpot_ms: float = Field(50.0, gt=0, le=10000)
    gpu_counts: list[int] = Field(default_factory=lambda: list(GPU_COUNTS))
    gpus: list[str] | None = Field(None, description="ServeRoofline GPU keys to include; all when empty")
    providers: list[str] | None = Field(None, description="Providers to price from; all when empty")
    conservative: bool = True
    # Recommend setups priced as a share of a larger instance (no provider rents that exact GPU count).
    allow_estimated_prices: bool = False
    calibration: CalibrationData | None = None

    @field_validator("gpu_counts")
    @classmethod
    def _counts(cls, v: list[int]) -> list[int]:
        bad = [n for n in v if n not in GPU_COUNTS]
        if bad or not v:
            raise ValueError(f"gpu_counts must be a non-empty subset of {list(GPU_COUNTS)}")
        return sorted(set(v))


class OfferOut(BaseModel):
    gpu_key: str
    provider: str
    instance: str
    num_gpus: int
    hourly_usd: float
    region: str
    available: bool | None
    source: str
    source_url: str
    fetched_at: str
    kind: Literal["cloud", "marketplace"] = "cloud"


class Row(BaseModel):
    id: str
    gpu_key: str
    gpu_name: str
    vendor: str
    memory_gib: float
    gpus: int
    status: Status
    status_detail: str = ""
    running: int | None = None
    roofline_ms: float | None = None
    hybrid_ms: float | None = None
    calibrated_ms: float | None = None
    tpot_ms: float | None = None  # the preferred estimate
    method: Method | None = None
    error_pct: float | None = None  # median TPOT error at the closest test of the paper, for `method`
    error_is_fallback: bool = False
    reference_test: str = ""
    reference_note: str = ""
    tpot_compare_ms: float | None = None  # tpot_ms, raised by error_pct in conservative mode
    meets_target: bool = False
    queueing: bool = False
    per_user_tok_s: float | None = None
    throughput_tok_s: float | None = None
    offer: OfferOut | None = None
    usd_per_hour: float | None = None
    price_estimated_from_per_gpu: bool = False
    usd_per_m_tokens: float | None = None
    calibrated: bool = False
    low_confidence: bool = False
    warnings: list[str] = Field(default_factory=list)


class EstimateResponse(BaseModel):
    model_label: str
    model_name: str
    model_source: str
    precision: str
    engine: str
    isl: int
    osl: int
    concurrency: int
    target_tpot_ms: float
    conservative: bool
    allow_estimated_prices: bool
    rows: list[Row]
    recommended: Row | None
    alternatives: list[Row]
    closest: Row | None
    summary: str
    notices: list[str]
    assumptions: list[str]
    prices_fetched_at: str | None
    serveroofline: dict[str, str]
    elapsed_ms: float
