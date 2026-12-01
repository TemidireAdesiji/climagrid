"""
USFS / NIFC WFIGS adapter: wildfire perimeter data.

Fetches fire perimeters from the National Interagency Fire Center (NIFC)
Wildland Fire Interagency Geospatial Services (WFIGS) ArcGIS REST API. The
full-history perimeter layer is queried (records from 2016 onward, updated
daily), filtered to fires that were burning at some point in the requested
time range.

No API key required. Public data.

Docs: https://data-nifc.opendata.arcgis.com/
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any

import pandas as pd
import requests

from climagrid.sources.base import BaseEnvironmentalSource, BoundingBox

# All-years perimeters (2016 onward, current season included).
_PERIMETERS_URL = (
    "https://services3.arcgis.com/T4QMspbfLg3qTGWY/arcgis/rest/services"
    "/WFIGS_Interagency_Perimeters/FeatureServer/0/query"
)

# Fields we want back
_OUT_FIELDS = "OBJECTID,poly_GISAcres,attr_FireDiscoveryDateTime,attr_ContainmentDateTime"

# Records requested per page; the service caps a single response.
_PAGE_SIZE = 1000

_COLUMNS = [
    "fire_centroid_lat",
    "fire_centroid_lon",
    "fire_area_ha",
    "fire_discovery_dt",
    "fire_contained_dt",
    "fire_active",
    "fire_geometry",
]


class WfigsAdapter(BaseEnvironmentalSource):
    """
    Fetches wildfire perimeter data from NIFC WFIGS for a bounding box.

    A fire is returned if it was discovered on or before ``end_dt`` and was
    still uncontained at ``start_dt`` or later. Many older records have no
    containment date; those are kept only if discovered within
    ``max_uncontained_days`` before ``start_dt``, so years-old records with a
    missing containment date are not treated as burning.

    For each asset location, the wildfire feature uses this data to compute:
    - Distance to the nearest fire perimeter boundary (0 inside a perimeter)
    - Whether that fire was still uncontained at ``end_dt``
    - Area of that fire

    A failed request raises an exception rather than returning an empty
    frame, so that "the data could not be fetched" is not mistaken for
    "there are no fires nearby".

    Parameters
    ----------
    timeout:
        HTTP timeout in seconds.
    session:
        Optional ``requests.Session``.
    max_uncontained_days:
        For records with no containment date, how many days before
        ``start_dt`` the fire may have been discovered and still be counted.
    """

    def __init__(
        self,
        timeout: int = 30,
        session: requests.Session | None = None,
        max_uncontained_days: int = 180,
    ):
        self._timeout = timeout
        self._session = session or requests.Session()
        self._max_uncontained_days = max_uncontained_days

    @property
    def source_name(self) -> str:
        return "usfs_wfigs"

    def fetch(
        self,
        bbox: BoundingBox,
        start_dt: datetime,
        end_dt: datetime,
    ) -> pd.DataFrame:
        """
        Fetch fire perimeters intersecting the bounding box during the time range.

        Returns a DataFrame with one row per fire: centroid lat/lon, area,
        discovery and containment times, whether the fire was active at
        ``end_dt``, and the perimeter geometry (GeoJSON) used for
        boundary-distance calculations. An empty DataFrame means the request
        succeeded and no fires matched.

        Raises
        ------
        requests.RequestException
            If the HTTP request fails.
        RuntimeError
            If the service returns an error payload.
        """
        start_dt = self._ensure_utc(start_dt)
        end_dt = self._ensure_utc(end_dt)

        geometry_filter = (
            f"{bbox.min_lon},{bbox.min_lat},{bbox.max_lon},{bbox.max_lat}"
        )
        params: dict[str, Any] = {
            "where": self._date_filter(start_dt, end_dt),
            "geometry": geometry_filter,
            "geometryType": "esriGeometryEnvelope",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": _OUT_FIELDS,
            "returnGeometry": "true",
            "geometryPrecision": "4",
            "outSR": "4326",
            "orderByFields": "OBJECTID",
            "resultRecordCount": _PAGE_SIZE,
            "f": "geojson",
        }

        features: list[dict] = []
        offset = 0
        while True:
            params["resultOffset"] = offset
            resp = self._session.get(
                _PERIMETERS_URL, params=params, timeout=self._timeout
            )
            resp.raise_for_status()
            page = resp.json()
            if "error" in page:
                raise RuntimeError(f"WFIGS query failed: {page['error']}")
            page_features = page.get("features", [])
            features.extend(page_features)
            more = bool(
                page.get("exceededTransferLimit")
                or page.get("properties", {}).get("exceededTransferLimit")
            )
            if not more or not page_features:
                break
            offset += len(page_features)

        return self._parse_geojson({"features": features}, end_dt)

    def _date_filter(self, start_dt: datetime, end_dt: datetime) -> str:
        """ArcGIS SQL ``where`` clause selecting fires burning during the range."""
        fmt = "%Y-%m-%d %H:%M:%S"
        start = start_dt.strftime(fmt)
        end = end_dt.strftime(fmt)
        oldest = (start_dt - timedelta(days=self._max_uncontained_days)).strftime(fmt)
        return (
            f"attr_FireDiscoveryDateTime <= TIMESTAMP '{end}' AND ("
            f"attr_ContainmentDateTime >= TIMESTAMP '{start}' OR ("
            "attr_ContainmentDateTime IS NULL AND "
            f"attr_FireDiscoveryDateTime >= TIMESTAMP '{oldest}'))"
        )

    def _parse_geojson(
        self, geojson: dict, end_dt: datetime | None = None
    ) -> pd.DataFrame:
        features = geojson.get("features", [])
        if not features:
            return self._empty_df()

        end_ts = pd.Timestamp(end_dt) if end_dt is not None else None
        rows = []
        for feature in features:
            props = feature.get("properties") or {}
            geom = feature.get("geometry") or {}

            centroid_lat, centroid_lon = _geojson_centroid(geom)
            discovered = _to_utc_timestamp(props.get("attr_FireDiscoveryDateTime"))
            contained = _to_utc_timestamp(props.get("attr_ContainmentDateTime"))
            active = contained is None or (end_ts is not None and contained > end_ts)

            rows.append(
                {
                    "fire_centroid_lat": centroid_lat,
                    "fire_centroid_lon": centroid_lon,
                    "fire_area_ha": (props.get("poly_GISAcres") or 0) * 0.404686,
                    "fire_discovery_dt": discovered,
                    "fire_contained_dt": contained,
                    "fire_active": active,
                    "fire_geometry": geom or None,
                }
            )

        return pd.DataFrame(rows, columns=_COLUMNS)

    @staticmethod
    def _empty_df() -> pd.DataFrame:
        return pd.DataFrame(columns=_COLUMNS)


def _to_utc_timestamp(value: Any) -> pd.Timestamp | None:
    """Parse an ArcGIS date (epoch milliseconds or ISO string) to a UTC Timestamp."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, int | float):
        return pd.Timestamp(value, unit="ms", tz="UTC")
    ts = pd.Timestamp(value)
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def _geojson_centroid(geometry: dict) -> tuple[float, float]:
    """Approximate centroid of a GeoJSON geometry."""
    geom_type = geometry.get("type", "")
    coords = geometry.get("coordinates", [])

    if geom_type == "Point":
        return float(coords[1]), float(coords[0])

    # Flatten all coordinate pairs for Polygon / MultiPolygon
    all_points: list[list[float]] = []

    def _flatten(c: list) -> None:
        if not c:
            return
        if isinstance(c[0], int | float):
            all_points.append(c)
        else:
            for sub in c:
                _flatten(sub)

    _flatten(coords)

    if not all_points:
        return 0.0, 0.0

    avg_lon = sum(p[0] for p in all_points) / len(all_points)
    avg_lat = sum(p[1] for p in all_points) / len(all_points)
    return avg_lat, avg_lon


def compute_proximity(
    asset_lat: float,
    asset_lon: float,
    fires_df: pd.DataFrame,
) -> tuple[float, bool, float]:
    """
    Compute wildfire proximity metrics for a single asset location.

    Distance is measured to the nearest point on each fire's perimeter
    boundary (0 when the asset lies inside a perimeter). Fires without a
    polygon geometry fall back to the distance to their centroid.

    Returns
    -------
    (nearest_km, any_active, nearest_area_ha)
    """
    if fires_df.empty:
        return float("inf"), False, 0.0

    distances = fires_df.apply(
        lambda row: _distance_to_fire_km(asset_lat, asset_lon, row),
        axis=1,
    )
    idx_min = distances.idxmin()
    nearest_km = float(distances[idx_min])
    active = bool(fires_df.loc[idx_min, "fire_active"])
    area_ha = float(fires_df.loc[idx_min, "fire_area_ha"])  # type: ignore[arg-type]
    return nearest_km, active, area_ha


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def _distance_to_fire_km(asset_lat: float, asset_lon: float, fire: pd.Series) -> float:
    """Distance in km from an asset to a fire perimeter (0 inside it)."""
    geom = fire.get("fire_geometry")
    if isinstance(geom, dict) and geom.get("type") in {"Polygon", "MultiPolygon"}:
        try:
            return _distance_to_polygon_km(asset_lat, asset_lon, geom)
        except Exception:  # malformed geometry: fall back to the centroid
            pass
    return _haversine(
        asset_lat, asset_lon, fire["fire_centroid_lat"], fire["fire_centroid_lon"]
    )


def _distance_to_polygon_km(asset_lat: float, asset_lon: float, geom: dict) -> float:
    """
    Distance from a point to a GeoJSON (Multi)Polygon, in km.

    Coordinates are projected to a local equirectangular plane centred on the
    asset, which is accurate to well under 1 percent at the distances that
    matter for the proximity score (a few hundred km or less).
    """
    import shapely
    from shapely.geometry import Point, shape
    from shapely.ops import transform

    km_per_deg_lat = 110.574
    km_per_deg_lon = 111.320 * math.cos(math.radians(asset_lat))

    def _project(x: Any, y: Any, z: Any = None) -> tuple[Any, Any]:
        return (x - asset_lon) * km_per_deg_lon, (y - asset_lat) * km_per_deg_lat

    polygon = shapely.make_valid(transform(_project, shape(geom)))
    return float(polygon.distance(Point(0.0, 0.0)))
