"""As-of research descriptors from approved local extracts. No network access."""

from __future__ import annotations

import math
from datetime import datetime

from pyproj import CRS, Transformer
from shapely.geometry import LineString, Polygon, box

from .corridors import Corridor
from .operations.archive import fingerprint
from .operations.gridpoint import instant, utc

MIN_DAYS = 30


def vintage(records: list[dict], decision: datetime) -> dict | None:
    """The effective date and actual availability must both precede the decision."""
    t = instant(decision)
    eligible = [
        r
        for r in records
        if instant(r["available"]) <= t and instant(r["observed"]) <= t
    ]
    return max(
        eligible,
        key=lambda r: (instant(r["observed"]), instant(r["available"]), r["version"]),
        default=None,
    )


def _metadata(record: dict) -> dict:
    if not record.get("source") or not record.get("version"):
        raise ValueError("Source and version required.")
    return {
        **{k: record[k] for k in ("source", "version", "observed", "available")},
        "fingerprint": fingerprint(record),
    }


def canopy(
    line: Corridor,
    layers: list[dict],
    decision: datetime,
    width_m: float,
    rationale: str,
) -> dict | None:
    """Area-weight a clipped, north-up NLCD canopy grid in a local equal-area CRS."""
    if not rationale.strip() or not math.isfinite(width_m) or width_m <= 0:
        raise ValueError("Justify a positive corridor half-width.")
    layer = vintage(layers, decision)
    if not layer:
        return None
    size = layer["resolution_m"]
    pixels = layer["pixels"]
    if (
        layer["year"] > instant(decision).year
        or "NLCD" not in layer["source"]
        or not 0 < size <= 1000
    ):
        raise ValueError("Expected a dated NLCD canopy extract in metres.")
    if not pixels or not pixels[0] or any(len(row) != len(pixels[0]) for row in pixels):
        raise ValueError("Expected a rectangular pixel matrix.")
    grid = CRS.from_user_input(layer["crs"])
    if not grid.is_projected or any(
        ax.unit_conversion_factor != 1 for ax in grid.axis_info[:2]
    ):
        raise ValueError("Expected a projected raster CRS in metres.")
    track = LineString(line.geometry["coordinates"])
    c = track.centroid
    local = CRS.from_proj4(
        f"+proj=laea +lat_0={c.y} +lon_0={c.x} +datum=WGS84 +units=m"
    )
    to_local = Transformer.from_crs(4326, local, always_xy=True)
    center = LineString([to_local.transform(x, y) for x, y in track.coords])
    outlines = [center.buffer(width_m * f) for f in (0.5, 1, 2)]
    if any(not b.is_valid or b.is_empty for b in outlines):
        raise ValueError("Invalid projected corridor.")
    project = Transformer.from_crs(grid, local, always_xy=True).transform
    west, north = layer["origin"]
    areas = [0.0, 0.0, 0.0]
    totals = [0.0, 0.0, 0.0]
    for i, row in enumerate(pixels):
        y = north - i * size
        for j, v in enumerate(row):
            if v is None:
                continue
            if not 0 <= v <= 100:
                raise ValueError("Replace NLCD no-data codes with null.")
            x = west + j * size
            pixel = Polygon(
                [
                    project(px, py)
                    for px, py in box(x, y - size, x + size, y).exterior.coords
                ]
            )
            for k, region in enumerate(outlines):
                area = region.intersection(pixel).area
                areas[k] += area
                totals[k] += area * v
    results = [
        dict(
            width_m=width_m * f,
            cover_pct=totals[k] / areas[k] if areas[k] > 0 else None,
            valid_fraction=min(1.0, areas[k] / outlines[k].area),
            valid_area_m2=areas[k],
        )
        for k, f in enumerate((0.5, 1, 2))
    ]
    return {
        **_metadata(layer),
        **results[1],
        "year": layer["year"],
        "resolution_m": size,
        "rationale": rationale,
        "sensitivity": results,
        "geometry_revision": line.revision,
    }


def wetness(records: list[dict], decision: datetime) -> dict | None:
    """Use one prior observation per UTC day from the same measurement series."""
    t = instant(decision)
    usable = [
        r for r in records if r.get("approved") is True and r["value"] is not None
    ]
    current = vintage([r for r in usable if r["source"] == "local"], t) or vintage(
        [r for r in usable if r["source"] == "SMAP L4"], t
    )
    if current is None:
        return None
    series = ("source", "version", "unit", "depth_cm", "support", "series_id")
    before = instant(current["observed"]).date()
    prior: dict[str, dict] = {}
    for r in usable:
        if any(r[k] != current[k] for k in series) or instant(r["available"]) > t:
            continue
        if not math.isfinite(r["value"]):
            raise ValueError("Non-finite moisture.")
        day = instant(r["observed"]).date()
        if day >= before:
            continue
        key = day.isoformat()
        if key not in prior or (instant(r["observed"]), instant(r["available"])) > (
            instant(prior[key]["observed"]),
            instant(prior[key]["available"]),
        ):
            prior[key] = r
    values = [r["value"] for r in prior.values()]
    value = current["value"]
    rank = sum((v < value) + 0.5 * (v == value) for v in values)
    return {
        **_metadata(current),
        **{k: current[k] for k in series},
        "value": value,
        "percentile": 100 * rank / len(values) if len(values) >= MIN_DAYS else None,
        "days": len(values),
        "reference": [min(prior), max(prior)] if prior else None,
        "history_revision": fingerprint(prior),
        "decision": utc(t),
    }


def descriptors(line: Corridor, context: dict, decision: datetime) -> dict:
    """Preserve separate vintages and missingness for canopy, wetness, terrain and leaf state."""
    result: dict = {
        "geometry_revision": line.revision,
        "decision": utc(decision),
        "wetness": wetness(context.get("moisture", []), decision),
        "canopy": canopy(
            line, context["canopy"], decision, context["width_m"], context["rationale"]
        )
        if context.get("canopy")
        else None,
    }
    for name, keys in [
        ("terrain", ("support", "slope_deg", "aspect_deg", "elevation_m")),
        ("leaf", ("support", "state")),
    ]:
        layer = vintage(context.get(name, []), decision)
        result[name] = (
            {**_metadata(layer), **{k: layer[k] for k in keys}} if layer else None
        )
    return result
