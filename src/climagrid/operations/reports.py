"""Downloadable maintenance planning briefs with explicit provenance."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from functools import lru_cache
from html import escape


@lru_cache(maxsize=1)
def pdf_renderer():
    try:
        from weasyprint import HTML
    except (ImportError, OSError):
        return None
    return HTML


def _peak(asset: dict) -> tuple:
    scored = [p for p in asset["forecast"] if p["score"] is not None]
    if not scored:
        return "", ""
    peak = max(scored, key=lambda p: p["score"])
    return peak["score"], peak["date"]


def _text(value) -> str:
    return "" if value is None else str(value)


def _cell(value) -> str:
    text = _text(value)
    # Spreadsheet editors may execute user-supplied IDs or notes as formulas.
    return (
        "'" + text
        if isinstance(value, str) and text.lstrip().startswith(("=", "+", "-", "@"))
        else text
    )


def _source(snapshot: dict) -> str:
    return (
        "Synthetic demonstration"
        if snapshot["mode"] == "demo"
        else "Utility inventory and attributed weather inputs"
    )


def report_assets(snapshot: dict, scope: str) -> list[dict]:
    assets = snapshot["assets"]
    if scope == "priority":
        assets = [
            asset
            for asset in assets
            if str(asset["band"]).lower() in {"high", "elevated"}
        ]
    if scope == "scheduled":
        assets = [asset for asset in assets if asset["status"] == "scheduled"]
    return sorted(
        assets,
        key=lambda asset: (
            (asset.get("planned_date") or "9999-12-31") if scope == "scheduled" else "",
            asset["score"] is None,
            -(asset["score"] or 0),
            asset["asset_id"],
        ),
    )


def csv_report(snapshot: dict, scope: str) -> str:
    out = io.StringIO(newline="")
    table = csv.writer(out)
    columns = [
        "asset_id",
        "name",
        "area",
        "lat",
        "lon",
        "asset_type",
        "score",
        "band",
        "driver",
        "action",
        "driver_value",
        "driver_unit",
        "standard",
        "fleet_percentile",
        "sample_hours",
        "source",
        "status",
        "planned_date",
        "note",
        "inspection_updated_at",
        "observed_at",
    ]
    table.writerow(
        [
            *columns,
            "outlook_peak",
            "outlook_peak_date",
            "data_source",
            "data_as_of",
            "forecast_method",
            "score_interpretation",
        ]
    )
    for asset in report_assets(snapshot, scope):
        table.writerow(
            [
                *(_cell(asset.get(col)) for col in columns),
                *_peak(asset),
                _source(snapshot),
                snapshot["as_of"],
                snapshot["forecast_method"],
                "Daily environmental exposure (0-100), not a failure probability.",
            ]
        )
    return out.getvalue()


def _report_time(iso: str | None) -> str:
    if not iso:
        return "No observations"
    dt = datetime.fromisoformat(iso).astimezone(timezone.utc)
    return dt.strftime("%b %d, %Y · %H:%M UTC")


def html_report(snapshot: dict, scope: str) -> str:
    assets = report_assets(snapshot, scope)

    def h(value):
        return escape(_text(value))

    entries = []
    for asset in assets:
        peak_score, peak_date = _peak(asset)
        outlook = (
            f"{peak_score:g}/100 on {peak_date}" if peak_date else "No scored outlook"
        )
        entries.append(f"""<article><header><div><span>{h(asset["asset_id"])} · {h(_text(asset.get("asset_type")).replace("_", " ").title())}</span>
          <h2>{h(asset["name"])}</h2></div><b>{h(asset["band"].capitalize())} · {h(asset["score"]) or "Unscored"}</b></header>
          <dl><dt>Site</dt><dd>{h(asset.get("area")) or "Unspecified"} · {h(asset.get("lat"))}, {h(asset.get("lon"))}</dd>
          <dt>Data through</dt><dd>{_report_time(asset.get("observed_at"))}</dd>
          <dt>Exposure driver</dt><dd>{h(asset["driver"]) or "No measurement"}</dd>
          <dt>Indicator value</dt><dd>{h(asset.get("driver_value")) or "—"} {h(asset.get("driver_unit"))} · {h(asset.get("standard"))}</dd>
          <dt>Weather coverage</dt><dd>{h(asset.get("sample_hours"))} sampled hours · {h(asset.get("source")) or h(_source(snapshot))}</dd>
          <dt>Recommended review</dt><dd>{h(asset["action"])}</dd>
          <dt>Outlook peak</dt><dd>{h(outlook)} · {h(snapshot["forecast_method"])}</dd>
          <dt>Inspection</dt><dd>{h(asset["status"]).capitalize()}</dd>
          <dt>Planned date</dt><dd>{h(asset.get("planned_date")) or "—"}</dd><dt>Field note</dt><dd>{h(asset.get("note")) or "None recorded"}</dd></dl></article>""")
    scope_label = {
        "priority": "Elevated and high exposure",
        "all": "All assets",
        "scheduled": "Scheduled inspections",
    }[scope]
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Maintenance brief · ClimaGrid</title><style>
*{{box-sizing:border-box}}body{{font:16px/1.5 system-ui,sans-serif;color:#152e29;max-width:850px;margin:3rem auto;padding:0 1.5rem}}
h1,h2,p{{margin:0 0 .6rem}}h1{{font-size:2.4rem;letter-spacing:-.04em}}h2{{font-size:1.15rem}}
section{{border-top:2px solid #294d43;padding-top:1.2rem}}article{{break-inside:avoid;padding:1rem 0;border-top:1px solid #bacbc5}}
header{{display:flex;align-items:start;justify-content:space-between;gap:1rem}}header span,small{{font-size:.8rem;color:#37554a}}
dl{{display:grid;grid-template-columns:minmax(8rem,27%) 1fr;margin:.4rem 0}}dd{{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}}
dt{{color:#48665b}}header b{{border:1px solid #d5e2db;border-radius:4px;background:#edf4ef;padding:2px 6px;font-size:.8em}}
@media print{{body{{margin:0;max-width:none;padding:0;font:10pt/1.36 sans-serif}}
h1{{font-size:22pt}}h2{{font-size:13pt}}article{{padding:10pt 0}}
dl{{margin:5pt 0}}dt,dd{{padding:1pt 0}}small,header span{{font-size:8pt}}
@page{{size:letter;margin:15mm 16mm 17mm;
@bottom-left{{content:"ClimaGrid  /  Maintenance brief";font:8pt sans-serif;color:#48665b}}
@bottom-right{{content:counter(page) " / " counter(pages);font:8pt sans-serif;color:#48665b}}}}}}
</style><body><p><strong>ClimaGrid</strong> / Operations</p><h1>Maintenance brief</h1>
<p>{h(snapshot["name"])} · {h(_source(snapshot))}</p>
<p><small>Prepared {h(datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))} · Data through {_report_time(snapshot["as_of"])}</small></p>
<section><h2>{h(scope_label)}</h2><p>{len(assets)} asset{"s" if len(assets) != 1 else ""} in scope. Scores summarize environmental exposure on a 0–100 scale. Prioritize engineering review using local condition records, loading, accessibility and crew procedures.</p></section>
{"".join(entries) or "<p>No assets meet this selection.</p>"}
<section><h2>Method and limitations</h2><p>{h(snapshot.get("methodology"))}</p><p>Outlook method: {h(snapshot["forecast_method"])}</p>
<p>Exposure scores do not estimate failure probability or establish safe working conditions. Missing measurements limit coverage.</p></section>
</body></html>"""
