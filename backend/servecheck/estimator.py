"""Run ServeRoofline over every (GPU, GPU count) and turn each estimate into a priced table row."""

from __future__ import annotations

from typing import Any

import serveroofline as sr

from . import cost
from .config import FALLBACK_ERROR_PCT, HIGH_ERROR_PCT
from .models import ModelError, ResolvedModel
from .pricing import PriceBook
from .schemas import CalibrationData, EstimateRequest, OfferOut, Row


def gpu_info(key: str) -> dict[str, Any]:
    hw = sr.GPUS[key]
    return {"gpu_key": key, "gpu_name": hw.name, "vendor": hw.vendor, "memory_gib": round(hw.mem_bytes / 2**30)}


def _status_from_error(msg: str) -> str:
    if "does not fit" in msg:
        return "not_fit"
    if "attention heads" in msg:
        return "invalid_split"
    return "error"


def _calibration_for(cal: CalibrationData | None, m: ResolvedModel, key: str, gpus: int, precision: str) -> Any:
    if cal is None or cal.gpu_key != key or cal.gpus != gpus or cal.precision != precision or cal.model != m.name:
        return None
    return sr.Calibration(**cal.model_dump())


def build_rows(req: EstimateRequest, m: ResolvedModel, book: PriceBook) -> tuple[list[Row], list[str]]:
    keys = req.gpus or list(sr.GPUS)
    unknown = [k for k in keys if k not in sr.GPUS]
    if unknown:
        raise ModelError(f"unknown GPU keys: {', '.join(unknown)}")
    precision = req.precision or m.precision
    notices: list[str] = []
    cal = req.calibration
    if cal is not None:
        if cal.model != m.name:
            notices.append(f"The calibration run is for {cal.model}, not {m.name}, so it is not applied.")
        elif cal.precision != precision:
            notices.append(f"The calibration run used {cal.precision}, not {precision}, so it is not applied.")
        elif cal.gpu_key not in keys or cal.gpus not in req.gpu_counts:
            notices.append(f"The calibrated setup ({cal.gpus}× {cal.gpu}) is filtered out of the table.")

    rows: list[Row] = []
    for key in keys:
        info = gpu_info(key)
        for n in req.gpu_counts:
            rid = f"{key}x{n}"
            calib = _calibration_for(cal, m, key, n, precision)
            try:
                est = sr.predict(
                    m.model,
                    key,
                    concurrency=req.concurrency,
                    isl=req.isl,
                    osl=req.osl,
                    gpus=n,
                    precision=req.precision,
                    engine=req.engine,
                    calibration=calib,
                )[0]
            except (ValueError, NotImplementedError) as e:
                msg = str(e)
                rows.append(Row(id=rid, gpus=n, status=_status_from_error(msg), status_detail=msg, **info))
                continue
            rows.append(_row(rid, n, info, est, req, book, calibrated=calib is not None))

    errors = [r for r in rows if r.status == "error"]
    if rows and len(errors) == len(rows):
        # The same failure on every GPU is a problem with the request, not with a GPU.
        raise ModelError(errors[0].status_detail)
    return rows, notices


def _row(
    rid: str, n: int, info: dict[str, Any], est: Any, req: EstimateRequest, book: PriceBook, calibrated: bool
) -> Row:
    ref = est.reference
    method = est.preferred
    error = {"calibrated": ref.roofline_one_run, "hybrid": ref.hybrid, "roofline": ref.roofline}[method]
    fallback = error is None
    if fallback:
        error = FALLBACK_ERROR_PCT
    tpot = float(est.best_ms)
    warnings = list(est.warnings)
    status = "may_not_start" if any(w.startswith("may not start") for w in warnings) else "ok"
    queueing = est.running < req.concurrency
    compare = cost.with_margin(tpot, error) if req.conservative else tpot
    tok_s = cost.throughput_tok_s(req.concurrency, est.running, tpot)

    quote = book.quote(info["gpu_key"], n, req.providers)
    usd_hr = quote.usd_per_hour if quote else None
    return Row(
        id=rid,
        gpus=n,
        status=status,
        running=est.running,
        roofline_ms=est.roofline_ms,
        hybrid_ms=est.hybrid_ms,
        calibrated_ms=est.calibrated_ms,
        tpot_ms=tpot,
        method=method,
        error_pct=error,
        error_is_fallback=fallback,
        reference_test=ref.test,
        reference_note=ref.note,
        tpot_compare_ms=compare,
        meets_target=status == "ok" and not queueing and compare <= req.target_tpot_ms,
        queueing=queueing,
        per_user_tok_s=cost.per_user_tok_s(tpot),
        throughput_tok_s=tok_s,
        offer=OfferOut(**quote.offer.as_dict()) if quote else None,
        usd_per_hour=usd_hr,
        price_estimated_from_per_gpu=bool(quote and quote.estimated_from_per_gpu),
        usd_per_m_tokens=cost.usd_per_million_tokens(usd_hr, tok_s) if usd_hr is not None else None,
        calibrated=calibrated,
        low_confidence=info["vendor"] == "amd" or error >= HIGH_ERROR_PCT,
        warnings=warnings,
        **info,
    )
