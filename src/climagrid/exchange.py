"""File-based screening and point-layer exchange without a web server."""

from __future__ import annotations

import json
import math
from pathlib import Path

from climagrid.operations.analytics import analyze_assets
from climagrid.operations.imports import (
    MAX_ASSETS,
    MAX_FILE_BYTES,
    MEASURES,
    ImportProblem,
    _asset,
    _field,
    parse_upload,
)


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ImportProblem(f"Repeated GeoJSON field {key!r}.")
        fields[key] = value
    return fields


def point_assets(contents: bytes, id_field: str = "asset_id") -> list[dict]:
    """Accept a bounded WGS84 point FeatureCollection with a stable ID property."""
    if len(contents) > MAX_FILE_BYTES:
        raise ImportProblem("Files must be 2 MiB or smaller.")
    try:
        data = json.loads(
            contents.decode("utf-8-sig"), object_pairs_hook=_unique_fields
        )
    except ImportProblem:
        raise
    except (ValueError, RecursionError) as exc:
        raise ImportProblem("Save a valid UTF-8 GeoJSON FeatureCollection.") from exc
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        raise ImportProblem("Export a GeoJSON FeatureCollection of WGS84 points.")
    features = data.get("features")
    if not isinstance(features, list) or not 1 <= len(features) <= MAX_ASSETS:
        raise ImportProblem(f"Supply between 1 and {MAX_ASSETS} point features.")
    if "crs" in data:
        raise ImportProblem(
            "Reproject to WGS84 and export RFC 7946 GeoJSON without a crs member."
        )
    assets = []
    seen = set()
    for n, feature in enumerate(features, 1):
        try:
            if (
                not isinstance(feature, dict)
                or feature.get("type") != "Feature"
                or "crs" in feature
            ):
                raise ImportProblem("Expected a WGS84 Feature.")
            props = feature.get("properties")
            if not isinstance(props, dict):
                raise ImportProblem(
                    "Supply a properties object with a stable asset ID."
                )
            geometry = feature.get("geometry")
            if (
                not isinstance(geometry, dict)
                or geometry.get("type") != "Point"
                or "crs" in geometry
            ):
                raise ImportProblem(
                    "Use Point geometry. Select a representative site for each line."
                )
            coords = geometry.get("coordinates")
            if (
                not isinstance(coords, list)
                or len(coords) not in (2, 3)
                or any(
                    type(v) not in (float, int) or abs(v) > 1e12 or not math.isfinite(v)
                    for v in coords
                )
            ):
                raise ImportProblem("Use numeric [longitude, latitude] coordinates.")
            identifier = props.get(id_field)
            if isinstance(identifier, int) and abs(identifier) > 9007199254740991:
                raise ImportProblem(
                    "Export long identifiers as text to preserve all digits."
                )
            if type(identifier) not in (str, int) or not str(identifier).strip():
                raise ImportProblem(f"Supply a text or integer {id_field!r} property.")
            site = _field(str(identifier).strip(), "asset_id", 128)
            if site in seen:
                raise ImportProblem(f"Duplicate asset_id {site!r}.")
            seen.add(site)
            fields = {"asset_id": site, "lon": str(coords[0]), "lat": str(coords[1])}
            for name in (
                "asset_type",
                "area",
                "name",
                "manufacturer",
                "voltage_kv",
                "install_year",
            ):
                value = props.get(name)
                if value is not None:
                    if type(value) not in (str, int, float):
                        raise ImportProblem(f"Use a single value for {name}.")
                    fields[name] = str(value).strip()
            assets.append(_asset(fields))
        except ImportProblem as exc:
            raise ImportProblem(f"Feature {n}: {exc}") from exc
    return assets


def screen(
    assets: str | Path, weather: str | Path, *, id_field: str = "asset_id"
) -> dict:
    """Replay the dashboard's daily screen offline with local files and no external calls."""

    def read(path: str | Path) -> bytes:
        with Path(path).open("rb") as stream:
            return stream.read(MAX_FILE_BYTES + 1)

    if Path(assets).suffix.lower() in {".geojson", ".json"}:
        sites = point_assets(read(assets), id_field)
    else:
        if id_field != "asset_id":
            raise ImportProblem("Use the asset_id header in equipment CSV files.")
        sites = parse_upload(read(assets), weather=False)
    rows = parse_upload(read(weather), weather=True)
    for row in rows:
        row["origins"] = {field: "Weather CSV" for field in MEASURES if field in row}
    return analyze_assets(sites, rows)


def exposure_geojson(snapshot: dict) -> str:
    """Serialize only spatial screening attributes. Omit crew notes and work decisions."""
    features = []
    for site in snapshot["assets"]:
        attributes = {
            key: site[key]
            for key in (
                "asset_id",
                "asset_type",
                "score",
                "band",
                "driver",
                "driver_value",
                "driver_unit",
                "driver_hours",
                "sample_hours",
                "observed_at",
                "peak_at",
            )
        }
        attributes.update(
            policy=snapshot["policy"],
            data_as_of=snapshot["as_of"],
            dataset="synthetic" if snapshot.get("mode") == "demo" else "imported",
            driver_source=(
                "Synthetic weather"
                if snapshot.get("mode") == "demo"
                else site["driver_source"]
            ),
        )
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [site["lon"], site["lat"]],
                },
                "properties": attributes,
            }
        )
    return json.dumps(
        {"type": "FeatureCollection", "features": features},
        allow_nan=False,
        ensure_ascii=False,
    )


def reconcile_points(
    contents: bytes, eligible: list[str], id_field: str = "asset_id"
) -> dict:
    """Audit a returned GIS copy without modifying the register or importing notes."""
    if len(contents) > MAX_FILE_BYTES:
        raise ImportProblem("Layer exceeds 2 MiB.")
    try:
        layer = json.loads(contents, object_pairs_hook=_unique_fields)
        if (
            layer["type"] != "FeatureCollection"
            or not isinstance(layer["features"], list)
            or len(layer["features"]) > MAX_ASSETS
        ):
            raise ValueError
    except (ValueError, KeyError, TypeError) as exc:
        raise ImportProblem(
            "Expected a point FeatureCollection of up to 1,000 sites."
        ) from exc
    seen: set[str] = set()
    duplicates = set()
    invalid = []
    for i, f in enumerate(layer["features"], 1):
        try:
            key = f["properties"][id_field]
            if not isinstance(key, str) or key.strip() != key or not key:
                raise ValueError
            point_assets(
                json.dumps({"type": "FeatureCollection", "features": [f]}).encode(),
                id_field,
            )
        except (ValueError, TypeError, KeyError):
            invalid.append(i)
            continue
        if key in seen:
            duplicates.add(key)
        seen.add(key)
    expected = set(eligible)
    return dict(
        matched=sorted((seen & expected) - duplicates),
        duplicates=sorted(duplicates),
        invalid_rows=invalid,
        unmatched=sorted(seen - expected),
        missing=sorted(expected - seen),
    )
