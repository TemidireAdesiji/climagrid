"""Opt-in WGS84 corridor research. Never mutates the point register."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

from pyproj import Geod
from shapely.geometry import LineString, box
from shapely.ops import unary_union

from .exchange import _unique_fields
from .operations.archive import fingerprint
from .operations.imports import MAX_ASSETS, MAX_FILE_BYTES, ImportProblem, _field

EARTH = Geod(ellps="WGS84")


@dataclass(frozen=True)
class Corridor:
    """Retain the original geometry with its content revision and geodesic length."""

    asset_id: str
    geometry: dict
    revision: str
    length_m: float


def _valid(x: object, limit: int) -> bool:
    return (
        type(x) in (float, int) and isinstance(x, (float, int)) and -limit <= x <= limit
    )


def corridors(contents: bytes, id_field: str = "asset_id") -> list[Corridor]:
    """Require explicit, single-part RFC 7946 LineStrings and text identifiers."""
    if len(contents) > MAX_FILE_BYTES:
        raise ImportProblem("Files must be 2 MiB or smaller.")
    try:
        layer = json.loads(
            contents.decode("utf-8-sig"), object_pairs_hook=_unique_fields
        )
        features = layer["features"]
        if (
            "crs" in layer
            or layer["type"] != "FeatureCollection"
            or not isinstance(features, list)
            or not 1 <= len(features) <= MAX_ASSETS
        ):
            raise ImportProblem("Expected 1–1,000 WGS84 features.")
        lines = []
        seen = set()
        for f in features:
            g = f["geometry"]
            aid = f["properties"][id_field]
            if not isinstance(aid, str) or not aid or aid != aid.strip() or aid in seen:
                raise ImportProblem(
                    "Supply unique, nonempty text keys without surrounding spaces."
                )
            seen.add(_field(aid, "asset_id", 128))
            if (
                f["type"] != "Feature"
                or g["type"] != "LineString"
                or "crs" in g
                or "crs" in f
            ):
                raise ImportProblem(
                    "Use WGS84 LineString only. Multipart segmentation is unsupported."
                )
            coords = g["coordinates"]
            if (
                not isinstance(coords, list)
                or len(coords) < 2
                or any(
                    not isinstance(pt, list)
                    or len(pt) != 2
                    or not _valid(pt[0], 180)
                    or not _valid(pt[1], 90)
                    for pt in coords
                )
            ):
                raise ImportProblem("Expected finite [longitude, latitude] pairs.")
            if any(
                abs(a[0] - b[0]) > 180 for a, b in zip(coords, coords[1:], strict=False)
            ):
                raise ImportProblem("Split dateline crossings before analysis.")
            length = EARTH.geometry_length(LineString(coords))
            if not math.isfinite(length) or length <= 0:
                raise ImportProblem("A line must have positive length.")
            lines.append(Corridor(aid, g, fingerprint(g), length))
        return lines
    except ImportProblem:
        raise
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise ImportProblem("Invalid WGS84 corridor layer or key.") from exc


def _sample(
    line: Corridor, spacing: float, lookup: Callable
) -> tuple[list[str | None], list[float]]:
    coords = line.geometry["coordinates"]
    cells = [lookup(*coords[0])]
    weights = [0.0]
    for a, b in zip(coords, coords[1:], strict=False):
        az, _, distance = EARTH.inv(*a, *b)
        if not distance:
            continue
        # Nested grids allow a direct sensitivity check at identical endpoints.
        steps = 2 * math.ceil(distance / spacing)
        if len(cells) + steps > 100000:
            raise ValueError("Increase spacing or shorten the corridor.")
        for j in range(1, steps + 1):
            xy = (
                b if j == steps else EARTH.fwd(a[0], a[1], az, distance * j / steps)[:2]
            )
            cells.append(lookup(*xy))
            weights[-1] += distance / (2 * steps)
            weights.append(distance / (2 * steps))
    return cells, weights


def assignment(
    line: Corridor,
    gusts: dict[str, float | None],
    *,
    spacing: float = 500,
    bounds: dict[str, list[float]] | None = None,
    lookup: Callable | None = None,
) -> dict:
    """Intersect documented WGS84 cell rectangles or sample a local point lookup."""
    if not math.isfinite(spacing) or spacing <= 0:
        raise ValueError("Use positive metre spacing.")
    if any(v is not None and (not math.isfinite(v) or v < 0) for v in gusts.values()):
        raise ValueError("Use nonnegative m/s or null.")
    lengths: dict[str, float] = defaultdict(float)
    sensitive = gap = False
    samples = 0
    coarse: set[str | None] = set()
    if bounds is not None:
        track = LineString(line.geometry["coordinates"])
        parts = []
        for cell, (x, y, x2, y2) in bounds.items():
            if not (-180 <= x < x2 <= 180 and -90 <= y < y2 <= 90):
                raise ValueError("Invalid cell bounds.")
            part = track.intersection(box(x, y, x2, y2))
            if part.length:
                parts.append(part)
                lengths[cell] = EARTH.geometry_length(part)
        covered = unary_union(parts)
        gap = (
            track.difference(covered).length > 1e-10
            or sum(p.length for p in parts) > covered.length + 1e-10
        )
    elif lookup:
        cells, weights = _sample(line, spacing, lookup)
        samples = len(cells)
        coarse = set(cells[::2])
        sensitive = coarse != set(cells)
        for name, weight in zip(cells, weights, strict=True):
            if name is None:
                gap = True
            else:
                lengths[name] += weight
    else:
        raise ValueError("Supply cell bounds or a local lookup.")
    known = {c: float(v) for c in sorted(lengths) if (v := gusts.get(c)) is not None}
    gap = gap or len(known) != len(lengths) or not known
    peak = max(known, key=lambda c: known[c]) if known else None
    mean = (
        None
        if gap
        else sum(lengths[c] * v for c, v in known.items()) / sum(lengths.values())
    )
    return dict(
        asset_id=line.asset_id,
        revision=line.revision,
        length_m=line.length_m,
        approximate=bounds is None,
        spacing_m=spacing,
        half_spacing_m=spacing / 2,
        samples=samples,
        coarse_cells=sorted(c for c in coarse if c is not None),
        cells=sorted(lengths),
        distinct=len(known),
        gap=bool(gap),
        density_sensitive=sensitive,
        short_crossing=sensitive or any(d < spacing for d in lengths.values()),
        peak=known.get(peak) if peak else None,
        contributor=peak,
        mean=mean,
    )
