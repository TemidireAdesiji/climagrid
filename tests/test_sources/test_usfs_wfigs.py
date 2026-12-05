"""Tests for WfigsAdapter and proximity calculation."""

from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import pytest
import requests
import responses as resp_mock

from climagrid.sources.base import BoundingBox
from climagrid.sources.usfs_wfigs import (
    _PERIMETERS_URL,
    WfigsAdapter,
    _haversine,
    compute_proximity,
)

_MOCK_GEOJSON = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {
                "OBJECTID": 1,
                "poly_GISAcres": 1234.5,
                "attr_FireDiscoveryDateTime": "2024-07-14T10:00:00Z",
                "attr_ContainmentDateTime": None,  # active fire
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [-97.20, 31.60],
                    [-97.10, 31.60],
                    [-97.10, 31.70],
                    [-97.20, 31.70],
                    [-97.20, 31.60],
                ]],
            },
        }
    ],
}


@resp_mock.activate
def test_fetch_returns_fire_dataframe():
    adapter = WfigsAdapter()
    bbox = BoundingBox(31.3, 31.9, -97.4, -96.9)
    start = datetime(2024, 7, 15, tzinfo=timezone.utc)
    end = datetime(2024, 7, 15, 6, tzinfo=timezone.utc)

    resp_mock.add(
        resp_mock.GET,
        _PERIMETERS_URL,
        json=_MOCK_GEOJSON,
        status=200,
    )

    df = adapter.fetch(bbox, start, end)

    assert not df.empty
    assert "fire_centroid_lat" in df.columns
    assert "fire_area_ha" in df.columns
    assert df["fire_active"].iloc[0] == True  # noqa: E712 (numpy bool comparison)
    # 1234.5 acres * 0.404686 = ~499.9 ha
    assert df["fire_area_ha"].iloc[0] == pytest.approx(1234.5 * 0.404686, abs=1.0)


@resp_mock.activate
def test_fetch_empty_returns_empty_df():
    adapter = WfigsAdapter()
    bbox = BoundingBox(31.3, 31.9, -97.4, -96.9)

    resp_mock.add(
        resp_mock.GET,
        _PERIMETERS_URL,
        json={"type": "FeatureCollection", "features": []},
        status=200,
    )

    df = adapter.fetch(
        bbox,
        datetime(2024, 7, 15, tzinfo=timezone.utc),
        datetime(2024, 7, 15, 6, tzinfo=timezone.utc),
    )
    assert df.empty


def test_compute_proximity_nearby(nearby_fires_df):
    # Asset at 31.55, -97.15; fire centroid at 31.65, -97.10 ≈ 12.7 km
    dist_km, active, area_ha = compute_proximity(31.55, -97.15, nearby_fires_df)
    assert 5 < dist_km < 25
    assert active is True
    assert area_ha > 0


def test_compute_proximity_empty(empty_fires_df):
    dist_km, active, area_ha = compute_proximity(31.55, -97.15, empty_fires_df)
    assert dist_km == float("inf")
    assert active is False
    assert area_ha == 0.0


def test_haversine_known_distance():
    # NYC (40.71, -74.01) to Boston (42.36, -71.06) ≈ 306 km
    dist = _haversine(40.71, -74.01, 42.36, -71.06)
    assert 280 < dist < 330


@resp_mock.activate
def test_fetch_filters_by_requested_dates():
    adapter = WfigsAdapter(max_uncontained_days=180)
    resp_mock.add(
        resp_mock.GET, _PERIMETERS_URL,
        json={"type": "FeatureCollection", "features": []}, status=200,
    )
    adapter.fetch(
        BoundingBox(31.3, 31.9, -97.4, -96.9),
        datetime(2022, 7, 1, tzinfo=timezone.utc),
        datetime(2022, 7, 31, tzinfo=timezone.utc),
    )
    where = parse_qs(urlparse(resp_mock.calls[0].request.url).query)["where"][0]
    assert "attr_FireDiscoveryDateTime <= TIMESTAMP '2022-07-31 00:00:00'" in where
    assert "attr_ContainmentDateTime >= TIMESTAMP '2022-07-01 00:00:00'" in where
    # Records with no containment date only count if discovered recently.
    assert "attr_FireDiscoveryDateTime >= TIMESTAMP '2022-01-02 00:00:00'" in where


@resp_mock.activate
def test_fetch_failure_raises_instead_of_returning_empty():
    # An empty frame means "no fires"; a failed request must not look like that.
    resp_mock.add(resp_mock.GET, _PERIMETERS_URL, status=500)
    with pytest.raises(requests.HTTPError):
        WfigsAdapter().fetch(
            BoundingBox(31.3, 31.9, -97.4, -96.9),
            datetime(2024, 7, 15, tzinfo=timezone.utc),
            datetime(2024, 7, 16, tzinfo=timezone.utc),
        )


@resp_mock.activate
def test_fetch_service_error_payload_raises():
    resp_mock.add(
        resp_mock.GET, _PERIMETERS_URL,
        json={"error": {"code": 400, "message": "Invalid query"}}, status=200,
    )
    with pytest.raises(RuntimeError, match="WFIGS query failed"):
        WfigsAdapter().fetch(
            BoundingBox(31.3, 31.9, -97.4, -96.9),
            datetime(2024, 7, 15, tzinfo=timezone.utc),
            datetime(2024, 7, 16, tzinfo=timezone.utc),
        )


@resp_mock.activate
def test_fetch_follows_pages():
    first = {
        "type": "FeatureCollection",
        "features": _MOCK_GEOJSON["features"],
        "properties": {"exceededTransferLimit": True},
    }
    resp_mock.add(resp_mock.GET, _PERIMETERS_URL, json=first, status=200)
    resp_mock.add(resp_mock.GET, _PERIMETERS_URL, json=_MOCK_GEOJSON, status=200)
    df = WfigsAdapter().fetch(
        BoundingBox(31.3, 31.9, -97.4, -96.9),
        datetime(2024, 7, 15, tzinfo=timezone.utc),
        datetime(2024, 7, 16, tzinfo=timezone.utc),
    )
    assert len(resp_mock.calls) == 2
    assert len(df) == 2


def test_fire_active_is_judged_at_end_of_range():
    feature = {
        "properties": {
            "poly_GISAcres": 10.0,
            "attr_FireDiscoveryDateTime": "2024-07-01T00:00:00Z",
            "attr_ContainmentDateTime": "2024-07-20T00:00:00Z",
        },
        "geometry": {"type": "Point", "coordinates": [-97.1, 31.6]},
    }
    adapter = WfigsAdapter()
    during = adapter._parse_geojson(
        {"features": [feature]}, datetime(2024, 7, 10, tzinfo=timezone.utc)
    )
    after = adapter._parse_geojson(
        {"features": [feature]}, datetime(2024, 7, 25, tzinfo=timezone.utc)
    )
    assert bool(during["fire_active"].iloc[0]) is True
    assert bool(after["fire_active"].iloc[0]) is False


def _square_fire(min_lat, min_lon, max_lat, max_lon):
    geom = {
        "type": "Polygon",
        "coordinates": [[
            [min_lon, min_lat], [max_lon, min_lat], [max_lon, max_lat],
            [min_lon, max_lat], [min_lon, min_lat],
        ]],
    }
    return WfigsAdapter()._parse_geojson(
        {"features": [{"properties": {"poly_GISAcres": 100.0}, "geometry": geom}]}
    )


def test_proximity_measures_to_perimeter_boundary():
    # A 1 degree square fire whose southern edge is 0.05 degrees (~5.5 km)
    # north of the asset. Its centroid is ~61 km away.
    fires = _square_fire(31.60, -97.65, 32.60, -96.65)
    dist_km, _, _ = compute_proximity(31.55, -97.15, fires)
    assert dist_km == pytest.approx(0.05 * 110.574, rel=0.01)


def test_proximity_is_zero_inside_perimeter():
    fires = _square_fire(31.0, -98.0, 32.0, -97.0)
    dist_km, _, _ = compute_proximity(31.55, -97.15, fires)
    assert dist_km == 0.0


# ---------------------------------------------------------------------------
# Integration test: hits the real USFS NIFC WFIGS ArcGIS API (no credentials required)
# Run with: pytest -m integration
# Uses a California bbox during a historically active fire period
# ---------------------------------------------------------------------------

@pytest.mark.integration
def test_live_fetch_returns_fire_data():
    # Northern California bbox: high fire activity in summer 2024
    bbox = BoundingBox(38.0, 40.5, -122.5, -120.0)
    adapter = WfigsAdapter()
    df = adapter.fetch(
        bbox,
        datetime(2024, 7, 1, tzinfo=timezone.utc),
        datetime(2024, 7, 31, tzinfo=timezone.utc),
    )

    # The API should return a valid (possibly empty) DataFrame without error
    import pandas as pd
    assert isinstance(df, pd.DataFrame), "fetch() did not return a DataFrame"
    if not df.empty:
        assert "fire_centroid_lat" in df.columns
        assert "fire_area_ha" in df.columns
        assert "fire_active" in df.columns
        assert (df["fire_area_ha"] >= 0).all(), "Negative fire area found"
