"""Export an estimate as CSV, Markdown or a print-ready HTML page (saved as PDF from the browser)."""

from __future__ import annotations

import csv
import io
from html import escape
from typing import Any

from .schemas import EstimateResponse, Row

CSV_FIELDS = [
    "gpu_name",
    "gpus",
    "status",
    "tpot_ms",
    "method",
    "error_pct",
    "tpot_compare_ms",
    "meets_target",
    "running",
    "queueing",
    "per_user_tok_s",
    "throughput_tok_s",
    "usd_per_hour",
    "usd_per_m_tokens",
    "provider",
    "instance",
    "price_estimated_from_per_gpu",
    "calibrated",
    "low_confidence",
    "reference_test",
    "status_detail",
    "warnings",
]


def _fmt(v: Any, digits: int = 2) -> str:
    if v is None:
        return "–"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return f"{v:,.{digits}f}"
    return str(v)


def _flat(r: Row) -> dict[str, Any]:
    d = r.model_dump()
    d["provider"] = r.offer.provider if r.offer else None
    d["instance"] = r.offer.instance if r.offer else None
    d["warnings"] = "; ".join(r.warnings)
    return d


def _sorted(rows: list[Row]) -> list[Row]:
    # The same order as the recommendation: within the target and rentable as is first, then by cost.
    return sorted(
        rows,
        key=lambda r: (
            not r.meets_target,
            r.usd_per_m_tokens is None,
            r.price_estimated_from_per_gpu,
            r.usd_per_m_tokens or 0,
            r.tpot_ms or 1e9,
        ),
    )


def to_csv(resp: EstimateResponse) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_FIELDS, extrasaction="ignore")
    w.writeheader()
    for r in _sorted(resp.rows):
        w.writerow({k: ("" if v is None else v) for k, v in _flat(r).items()})
    return buf.getvalue()


def _setting_lines(resp: EstimateResponse) -> list[tuple[str, str]]:
    return [
        ("Model", f"{resp.model_label} ({resp.model_name}, {resp.precision})"),
        ("Engine", resp.engine),
        ("Prompt / output tokens", f"{resp.isl} / {resp.osl}"),
        ("Concurrency", str(resp.concurrency)),
        ("Target TPOT", f"{resp.target_tpot_ms:g} ms ({1000 / resp.target_tpot_ms:.1f} tok/s per user)"),
        ("Conservative margin", "on" if resp.conservative else "off"),
        ("Prices snapshot", resp.prices_fetched_at or "none"),
        ("ServeRoofline", f"{resp.serveroofline['version']} @ {resp.serveroofline['commit'][:7]}"),
    ]


def _shown(resp: EstimateResponse) -> list[Row]:
    """Rows for the report tables: setups that ran, in report order."""
    return [r for r in _sorted(resp.rows) if r.status not in ("not_fit", "invalid_split", "error")]


def _table_rows(resp: EstimateResponse) -> list[list[str]]:
    out = []
    for r in _shown(resp):
        out.append(
            [
                f"{r.gpus}× {r.gpu_name}",
                _fmt(r.tpot_ms, 1),
                f"±{_fmt(r.error_pct, 1)}%",
                "yes" if r.meets_target else "no",
                _fmt(r.usd_per_hour),
                _fmt(r.usd_per_m_tokens, 3),
                r.offer.provider if r.offer else "–",
                ", ".join(
                    t
                    for t, on in (
                        ("calibrated", r.calibrated),
                        ("low confidence", r.low_confidence),
                        ("queueing", r.queueing),
                        ("may not start", r.status == "may_not_start"),
                        ("per-GPU price", r.price_estimated_from_per_gpu),
                    )
                    if on
                ),
            ]
        )
    return out


HEAD = ["Setup", "TPOT ms", "Error", "Meets target", "$/hour", "$/1M tok", "Provider", "Flags"]


def to_markdown(resp: EstimateResponse) -> str:
    lines = ["# ServeCheck report", ""]
    lines += [f"- **{k}:** {v}" for k, v in _setting_lines(resp)]
    lines += ["", "## Recommendation", "", resp.summary, ""]
    if resp.notices:
        lines += ["## Notices", ""] + [f"- {n}" for n in resp.notices] + [""]
    lines += ["## Estimates", "", "| " + " | ".join(HEAD) + " |", "|" + "---|" * len(HEAD)]
    lines += ["| " + " | ".join(c.replace("|", "/") for c in row) + " |" for row in _table_rows(resp)]
    skipped = [r for r in resp.rows if r.status in ("not_fit", "invalid_split")]
    if skipped:
        lines += ["", f"Not runnable: {', '.join(f'{r.gpus}× {r.gpu_name}' for r in skipped)}."]
    lines += ["", "## Assumptions", ""] + [f"- {a}" for a in resp.assumptions]
    lines += [
        "",
        f"Estimates by ServeRoofline ({resp.serveroofline['repo']}, Apache-2.0), "
        f"method from {resp.serveroofline['paper']}.",
        "",
    ]
    return "\n".join(lines)


_CSS = """
body{font:14px/1.5 system-ui,sans-serif;color:#111;max-width:1000px;margin:2rem auto;padding:0 1rem}
h1{font-size:1.5rem;margin:0 0 .25rem}h2{font-size:1.1rem;margin:1.5rem 0 .5rem}
dl{display:grid;grid-template-columns:max-content 1fr;gap:.15rem 1rem;margin:0}dt{color:#555}
.rec{border:2px solid #111;border-radius:8px;padding:.75rem 1rem}
table{border-collapse:collapse;width:100%;font-size:12.5px}th,td{border-bottom:1px solid #ddd;padding:.3rem .4rem;
text-align:left}th{background:#f4f4f4}td.n{text-align:right;font-variant-numeric:tabular-nums}
tr.ok td:first-child{font-weight:600}ul{padding-left:1.2rem}.muted{color:#666;font-size:12px}
@media print{body{margin:0}.rec{break-inside:avoid}}
"""


def to_html(resp: EstimateResponse) -> str:
    e = escape
    settings = "".join(f"<dt>{e(k)}</dt><dd>{e(v)}</dd>" for k, v in _setting_lines(resp))
    body = []
    for row, r in zip(_table_rows(resp), _shown(resp), strict=True):
        cells = "".join(f'<td class="{"n" if i in (1, 4, 5) else ""}">{e(c)}</td>' for i, c in enumerate(row))
        body.append(f'<tr class="{"ok" if r.meets_target else ""}">{cells}</tr>')
    notices = "".join(f"<li>{e(n)}</li>" for n in resp.notices)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>ServeCheck report – {e(resp.model_label)}</title><style>{_CSS}</style></head><body>
<h1>ServeCheck report</h1><p class="muted">Use your browser's Print → Save as PDF to keep a PDF copy.</p>
<dl>{settings}</dl>
<h2>Recommendation</h2><div class="rec">{e(resp.summary)}</div>
{f"<h2>Notices</h2><ul>{notices}</ul>" if notices else ""}
<h2>Estimates</h2><table><thead><tr>{"".join(f"<th>{e(h)}</th>" for h in HEAD)}</tr></thead>
<tbody>{"".join(body)}</tbody></table>
<h2>Assumptions</h2><ul>{"".join(f"<li>{e(a)}</li>" for a in resp.assumptions)}</ul>
<p class="muted">Estimates by ServeRoofline ({e(resp.serveroofline["repo"])}, Apache-2.0), method from
{e(resp.serveroofline["paper"])}. Prices: Shadeform catalog and Azure Retail Prices API.</p>
</body></html>"""
