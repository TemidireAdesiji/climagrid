"""Deterministic offline geometry regressions."""

import json

import pytest

from climagrid.corridors import assignment, corridors
from climagrid.exchange import point_assets
from climagrid.operations.imports import ImportProblem

COORDS = [[-120, 47], [-119.98, 47]]


def layer(coords=COORDS, key="0007", kind="LineString", n=1):
    return json.dumps(
        dict(
            type="FeatureCollection",
            features=[
                dict(
                    type="Feature",
                    properties={"key": key},
                    geometry=dict(type=kind, coordinates=coords),
                )
            ]
            * n,
        )
    ).encode()


@pytest.mark.parametrize(
    "bad",
    [
        layer(n=2),
        layer(key=7),
        layer(key=" "),
        layer(kind="MultiLineString"),
        layer([[47, -120], [47, -119]]),
        layer([[-120, 91], [-119, 47]]),
        layer([[-120, 47], [-120, 47]]),
        layer([[-120, float("nan")], [-119, 47]]),
        layer(n=1001),
        b"x" * 2097153,
        layer(kind="Point"),
    ],
)
def test_invalid_geometry(bad):
    with pytest.raises(ImportProblem):
        corridors(bad, "key")


def test_unchanged_points_and_lines():
    assert point_assets(layer([-120, 47], kind="Point"), "key") == [
        dict(asset_id="0007", lat=47, lon=-120)
    ]
    line = corridors(layer(), "key")[0]
    assert line.asset_id == "0007" and line.geometry["coordinates"] == COORDS
    assert 1500 < line.length_m < 1540
    rev = corridors(layer(list(reversed(COORDS))), "key")[0]
    assert (
        rev.length_m == pytest.approx(line.length_m) and line.revision != rev.revision
    )
    assert corridors(layer(), "key")[0].revision == line.revision


def test_sampling_and_short_crossing():
    short = corridors(layer([[-120, 47], [-119.9999, 47]]), "key")[0]
    one = assignment(short, {"A": 0}, spacing=100, lookup=lambda x, y: "A")
    assert one["peak"] == 0 and one["distinct"] == 1 and one["approximate"]
    line = corridors(layer(), "key")[0]

    def lookup(x, y):
        return "B" if -119.991 < x < -119.989 else "A"

    result = assignment(line, {"A": 10, "B": 22}, spacing=2000, lookup=lookup)
    assert result["peak"] == 22 and result["contributor"] == "B"
    assert result["density_sensitive"] and result["short_crossing"]
    assert result["distinct"] == 2 and result["samples"] == 3
    gap = assignment(
        line,
        {"A": 20},
        spacing=2000,
        lookup=lambda x, y: None if lookup(x, y) == "B" else "A",
    )
    assert gap["gap"] and gap["mean"] is None


def test_documented_bounds_unknown_middle_and_missing_gust():
    line = corridors(layer(), "key")[0]
    bounds = {"A": [-121, 46, -119.991, 48], "B": [-119.989, 46, -119, 48]}
    r = assignment(line, {"A": 0, "B": 25}, bounds=bounds)
    assert r["gap"] and not r["approximate"] and r["mean"] is None
    bounds["C"] = [-119.991, 46, -119.989, 48]
    weather = {"A": 0, "B": 25, "C": None}
    assert assignment(line, weather, bounds=bounds)["gap"]
    weather["C"] = 10
    r = assignment(line, weather, bounds=bounds)
    assert not r["gap"] and r["distinct"] == 3 and r["short_crossing"]
    assert r["mean"] == pytest.approx(12.25, abs=0.01)
