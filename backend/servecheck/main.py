"""ServeCheck HTTP API. In production it also serves the built frontend.

ServeCheck runs on the user's own machine: `servecheck serve` (or ./run.sh) binds it to 127.0.0.1. Versioned
endpoints live under /api/v1; /api/health is unversioned so health checks never need to change.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal

import serveroofline as sr
from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from serveroofline import api as sr_api

from . import __version__, log, report
from .config import GPU_COUNTS, SUPPORTED_ARCHITECTURES, Settings, get_settings
from .estimator import gpu_info
from .middleware import BodyLimit, HostCheck, SecurityHeaders
from .models import ModelError, builtin_models, resolve
from .prices import PROVIDERS
from .prices.refresh import refresh_all
from .prices.store import PriceStore
from .schemas import CalibrationOut, EstimateRequest, EstimateResponse
from .service import run_estimate, serveroofline_info

logger = logging.getLogger("servecheck")
REFRESH_CHECK_S = 900  # how often the background loop checks whether prices are older than the TTL


def _store(request: Request) -> PriceStore:
    store: PriceStore = request.app.state.store
    return store


async def _refresh_loop(settings: Settings, store: PriceStore) -> None:
    while True:
        if store.needs_refresh(settings.price_ttl_hours):
            try:
                await asyncio.to_thread(refresh_all, settings, store, PROVIDERS)
            except Exception:
                logger.exception("price refresh crashed")
        await asyncio.sleep(min(REFRESH_CHECK_S, settings.price_ttl_hours * 3600))


def provider_status(store: PriceStore, settings: Settings) -> list[dict[str, Any]]:
    states = store.load()
    out = []
    for p in PROVIDERS:
        s = states.get(p.id)
        out.append(
            {
                "id": p.id,
                "name": p.name,
                "kind": p.kind,
                "status": s.status if s else ("disabled" if p.id in settings.disabled_providers else "pending"),
                "fetched_at": s.fetched_at if s else None,
                "attempted_at": s.attempted_at if s else None,
                "error": s.error if s else p.missing_requirement(settings),
                "offers": len(s.offers) if s else 0,
                "docs_url": p.docs_url,
            }
        )
    return out


def build_router() -> APIRouter:
    api = APIRouter(prefix="/api/v1")

    @api.get("/meta")
    def meta(request: Request) -> dict[str, Any]:
        settings: Settings = request.app.state.settings
        book = _store(request).book()
        priced = book.gpu_keys()
        return {
            "version": __version__,
            "gpus": [gpu_info(k) | {"in_training": k in sr_api.TRAINING_GPUS, "priced": k in priced} for k in sr.GPUS],
            "models": builtin_models(),
            "precisions": list(sr_api.PRECISIONS),
            "engines": list(sr_api.ENGINES),
            "gpu_counts": list(GPU_COUNTS),
            "providers": book.providers(),
            "provider_status": provider_status(_store(request), settings),
            "prices_fetched_at": book.fetched_at,
            "supported_architectures": SUPPORTED_ARCHITECTURES,
            "serveroofline": serveroofline_info(),
        }

    @api.post("/prices/refresh")
    async def refresh_prices(request: Request) -> dict[str, Any]:
        """Fetch prices from every provider now. Waits for the fetch (a few seconds) and returns the new status."""
        settings: Settings = request.app.state.settings
        await asyncio.to_thread(refresh_all, settings, _store(request), PROVIDERS)
        return {"provider_status": provider_status(_store(request), settings)}

    @api.post("/estimate")
    def estimate(req: EstimateRequest, request: Request) -> EstimateResponse:
        return run_estimate(req, _store(request).book())

    @api.post("/calibration")
    def calibration(
        request: Request,
        file: Annotated[UploadFile, File(description="JSON written by `vllm bench serve --save-result`")],
        gpu: Annotated[str, Form()],
        gpus: Annotated[int, Form(ge=1, le=8)] = 1,
        isl: Annotated[int, Form(ge=1)] = 1024,
        osl: Annotated[int, Form(ge=1)] = 1024,
        engine: Annotated[Literal["vllm", "sglang"], Form()] = "vllm",
        precision: Annotated[str | None, Form()] = None,
        repo: Annotated[str | None, Form()] = None,
        config_json: Annotated[str | None, Form(description="An uploaded config.json, as JSON text")] = None,
    ) -> CalibrationOut:
        limit = request.app.state.settings.max_upload_bytes
        raw = file.file.read(limit + 1)
        if len(raw) > limit:
            raise HTTPException(413, f"The benchmark result is larger than {limit:,} bytes.")
        try:
            result = json.loads(raw)
            config = json.loads(config_json) if config_json else None
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise HTTPException(422, "The benchmark result (or model config) is not valid JSON.") from None
        if not isinstance(result, dict):
            raise HTTPException(422, "The benchmark result must be a JSON object.")
        if config is not None and not isinstance(config, dict):
            raise HTTPException(422, "The model config must be a JSON object.")
        if gpu not in sr.GPUS:
            raise HTTPException(422, f"Unknown GPU key {gpu!r}.")
        m = resolve(repo if config is None else None, config)
        try:
            cal = sr.calibration(
                result, m.ref, gpu, isl=isl, osl=osl, gpus=gpus, precision=precision or None, engine=engine
            )
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        fields = {k: getattr(cal, k) for k in CalibrationOut.model_fields if k not in ("factor", "gpu_name")}
        return CalibrationOut(**fields, factor=cal.factor, gpu_name=sr.GPUS[gpu].name)

    media = {"csv": ("text/csv", "csv"), "md": ("text/markdown", "md"), "html": ("text/html", "html")}

    @api.post("/report")
    def export_report(req: EstimateRequest, request: Request, format: Literal["csv", "md", "html"] = "md") -> Response:
        resp = run_estimate(req, _store(request).book())
        body = {"csv": report.to_csv, "md": report.to_markdown, "html": report.to_html}[format](resp)
        mime, ext = media[format]
        slug = "".join(c if c.isalnum() or c in "-_." else "-" for c in resp.model_name)[:60]
        return Response(
            body,
            media_type=f"{mime}; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="servecheck-{slug}.{ext}"'},
        )

    return api


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    log.configure(settings.log_level, settings.log_json)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store = PriceStore(settings.prices_path)
        app.state.store = store
        task = asyncio.create_task(_refresh_loop(settings, store)) if settings.refresh_on_start else None
        yield
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    app = FastAPI(
        title="ServeCheck",
        version=__version__,
        description="Pick the cheapest GPU that meets an LLM serving latency target.",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings
    # Available before the lifespan runs too (tests that skip it, scripts that import the app).
    app.state.store = PriceStore(settings.prices_path)

    @app.exception_handler(ModelError)
    async def _model_error(_: Request, exc: ModelError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal error. It has been logged."})

    @app.get("/api/health", tags=["ops"])
    def health() -> dict[str, Any]:
        return {"ok": True, "version": __version__}

    app.include_router(build_router())

    if settings.frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="frontend")

    # Added innermost first: the Host check runs before anything else.
    app.add_middleware(SecurityHeaders)
    app.add_middleware(
        BodyLimit,
        default_limit=settings.max_body_bytes,
        limits={"/api/v1/calibration": settings.max_upload_bytes + 256 * 1024},  # room for the form fields
    )
    app.add_middleware(HostCheck, allowed=settings.allowed_host_list)
    return app


app = create_app()
