"""
High-level pipeline orchestrator: fetch, join, and featurize in one call.

This is the primary entry point for users who don't want to wire up
individual adapters manually.
"""

from __future__ import annotations

import importlib
import warnings
from datetime import datetime
from pathlib import Path

import pandas as pd

from climagrid.assets.joiner import AssetEnvironmentJoiner
from climagrid.assets.registry import AssetRegistry
from climagrid.sources.base import BoundingBox

_SOURCE_MAP = {
    "nasa_power": ("climagrid.sources.nasa_power", "NasaPowerAdapter"),
    "noaa_hrrr":  ("climagrid.sources.noaa_hrrr",  "HrrrAdapter"),
    "noaa_ncei":  ("climagrid.sources.noaa_ncei",  "NceiAdapter"),
    "usda_nrcs":  ("climagrid.sources.usda_nrcs",  "NrcsAdapter"),
    "usfs_wfigs": ("climagrid.sources.usfs_wfigs", "WfigsAdapter"),
}

_FEATURE_MAP = {
    "thermal":       ("climagrid.features.thermal",       "ThermalStressIndex"),
    "freeze_thaw":   ("climagrid.features.freeze_thaw",   "FreezeThawtCycleCounter"),
    "ice_loading":   ("climagrid.features.ice_loading",   "IceLoadingRisk"),
    "soil":          ("climagrid.features.soil",          "SoilSaturationIndex"),
    "wildfire":      ("climagrid.features.wildfire",      "WildfireProximityScore"),
    "conductor_sag": ("climagrid.features.conductor_sag", "ConductorSagIndex"),
}


def run(
    assets: AssetRegistry | str | Path,
    start_dt: datetime,
    end_dt: datetime,
    *,
    sources: list[str] | None = None,
    features: list[str] | str = "all",
    bbox_radius_km: float = 50.0,
    max_join_distance_km: float = 100.0,
    source_kwargs: dict[str, dict] | None = None,
) -> pd.DataFrame:
    """
    Fetch environmental data, join it to assets, and compute stress features.

    Parameters
    ----------
    assets:
        An AssetRegistry instance, or a path to an asset CSV/GeoJSON file.
    start_dt:
        Start of the time range (UTC-aware recommended).
    end_dt:
        End of the time range (UTC-aware recommended).
    sources:
        List of source names to fetch from. Valid values:
        ``"nasa_power"``, ``"noaa_hrrr"``, ``"noaa_ncei"``, ``"usda_nrcs"``,
        ``"usfs_wfigs"``. Defaults to ``["nasa_power"]``.
    features:
        List of feature names to compute, or ``"all"`` (default).
        Valid values: ``"thermal"``, ``"freeze_thaw"``, ``"ice_loading"``,
        ``"soil"``, ``"wildfire"``, ``"conductor_sag"``.
    bbox_radius_km:
        Margin in km added around the full asset extent when building the
        bounding box for grid and station sources. Point-based sources (e.g.
        NASA POWER) ignore this and fetch one location per asset. Default 50 km.
    max_join_distance_km:
        Maximum distance for spatial join. Assets farther than this from
        any data point will have NaN environmental values. Default 100 km.
    source_kwargs:
        Optional dict of keyword arguments passed to each source adapter.
        E.g. ``{"noaa_ncei": {"token": "my-cdo-token"}}``.

    Returns
    -------
    pd.DataFrame
        Wide-form DataFrame: one row per (asset_id, timestamp), with all
        environmental and feature columns present.

    Example
    -------
    >>> import climagrid
    >>> from datetime import datetime, timezone
    >>> df = climagrid.run(
    ...     "assets.csv",
    ...     start_dt=datetime(2024, 7, 1, tzinfo=timezone.utc),
    ...     end_dt=datetime(2024, 7, 2, tzinfo=timezone.utc),
    ...     sources=["nasa_power"],
    ...     features="all",
    ... )
    >>> df.columns.tolist()
    ['asset_id', 'timestamp', 'lat', 'lon', 'nasa_temperature_2m', ...]
    """
    if sources is None:
        sources = ["nasa_power"]
    if source_kwargs is None:
        source_kwargs = {}

    # Validate inputs upfront before any I/O
    for source_name in sources:
        if source_name not in _SOURCE_MAP:
            raise ValueError(f"Unknown source '{source_name}'. Valid: {list(_SOURCE_MAP)}")

    feature_names: list[str]
    if features == "all":
        feature_names = list(_FEATURE_MAP.keys())
    else:
        feature_names = list(features)
        for feat_name in feature_names:
            if feat_name not in _FEATURE_MAP:
                raise ValueError(f"Unknown feature '{feat_name}'. Valid: {list(_FEATURE_MAP)}")

    # Resolve asset registry
    if not isinstance(assets, AssetRegistry):
        assets = AssetRegistry(assets)

    # Build a bounding box that covers ALL assets (plus a margin), so grid and
    # station sources see the full asset extent rather than a single centroid.
    asset_lats = assets.assets["lat"].values
    asset_lons = assets.assets["lon"].values
    margin_deg = bbox_radius_km / 111.0
    bbox = BoundingBox(
        min_lat=max(float(asset_lats.min()) - margin_deg, -90.0),
        max_lat=min(float(asset_lats.max()) + margin_deg, 90.0),
        min_lon=max(float(asset_lons.min()) - margin_deg, -180.0),
        max_lon=min(float(asset_lons.max()) + margin_deg, 180.0),
    )

    # Unique asset locations for point-based sources: one fetch per location so
    # geographically spread assets each get weather at their own position.
    asset_points = [
        (float(lat), float(lon))
        for lat, lon in pd.DataFrame({"lat": asset_lats, "lon": asset_lons})
        .drop_duplicates()
        .itertuples(index=False, name=None)
    ]

    # Fetch from each source and merge
    env_frames: list[pd.DataFrame] = []
    joiner = AssetEnvironmentJoiner(max_distance_km=max_join_distance_km)
    # WFIGS fire perimeters are kept separate for the wildfire feature. None means
    # no fire data is available (not requested, or the fetch failed), which the
    # feature reports as NaN rather than as zero risk.
    fires_raw: pd.DataFrame | None = None

    for source_name in sources:
        module_path, class_name = _SOURCE_MAP[source_name]
        mod = importlib.import_module(module_path)
        adapter_cls = getattr(mod, class_name)
        kwargs = source_kwargs.get(source_name, {})
        adapter = adapter_cls(**kwargs)

        try:
            if adapter.point_based:
                raw = adapter.fetch_points(asset_points, start_dt, end_dt)
            else:
                raw = adapter.fetch(bbox, start_dt, end_dt)
        except Exception as exc:
            warnings.warn(
                f"Source '{source_name}' failed: {exc}. Skipping.",
                UserWarning,
                stacklevel=2,
            )
            continue

        # WFIGS returns one row per fire (not a lat/lon time series), so it is
        # not joined to assets; the wildfire feature measures distances from it.
        # An empty result here means the query succeeded and found no fires.
        if source_name == "usfs_wfigs":
            fires_raw = raw
            continue

        if raw.empty:
            continue

        joined = joiner.join(assets, raw)
        env_frames.append(joined)

    if not env_frames:
        return pd.DataFrame()

    # Merge all sources on (asset_id, timestamp)
    result = env_frames[0]
    for frame in env_frames[1:]:
        merge_on = [c for c in ["asset_id", "timestamp", "lat", "lon"] if c in result.columns and c in frame.columns]
        result = result.merge(frame, on=merge_on, how="outer", suffixes=("", "_dup"))
        # Drop duplicate columns
        dup_cols = [c for c in result.columns if c.endswith("_dup")]
        result = result.drop(columns=dup_cols)

    # Apply feature computations
    for feat_name in feature_names:
        module_path, class_name = _FEATURE_MAP[feat_name]
        mod = importlib.import_module(module_path)
        feat_cls = getattr(mod, class_name)
        try:
            if feat_name == "wildfire":
                result = feat_cls().compute(result, fires_raw)
            else:
                result = feat_cls().compute(result)
        except Exception as exc:
            warnings.warn(
                f"Feature '{feat_name}' failed: {exc}. Skipping.",
                UserWarning,
                stacklevel=2,
            )

    return result.reset_index(drop=True)  # type: ignore[no-any-return]
