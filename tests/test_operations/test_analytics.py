from datetime import datetime, timedelta, timezone

import pytest

from climagrid.operations.analytics import analyze_assets
from climagrid.operations.demo import demo_snapshot

SITE = {"asset_id": "T", "asset_type": "transformer", "lat": 47.4, "lon": -120.4}


def day_of_weather(site="T", start="2025-08-18", hot_hours=12):
    midnight = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
    return [
        {
            "asset_id": site,
            "timestamp": (midnight + timedelta(hours=i)).isoformat(),
            "temperature_c": 36 if i < hot_hours else 35,
        }
        for i in range(24)
    ]


def test_full_heat_day_and_independent_transformer_metric():
    snapshot = analyze_assets([SITE], day_of_weather())
    asset = snapshot["assets"][0]
    assert (asset["score"], asset["band"], asset["driver"]) == (
        50,
        "elevated",
        "Heat exposure",
    )
    assert asset["sample_hours"] == 24
    assert asset["driver_value"] == 12
    factor = next(
        m["value"]
        for m in asset["metrics"]
        if m["label"] == "Modeled thermal aging factor"
    )
    assert 0 < factor < 1
    assert snapshot["forecast_method"] == "Persistence baseline"
    assert [p["score"] for p in asset["forecast"]] == [50] * 7
    assert asset["forecast"][-1]["date"] == "2025-08-25"


def test_partial_weather_coverage_is_explicit_and_cannot_leak_across_assets():
    assets = [
        SITE,
        {**SITE, "asset_id": "L", "asset_type": "overhead_line"},
        {**SITE, "asset_id": "EMPTY"},
    ]
    rows = day_of_weather()[:-1] + [
        {
            "asset_id": "L",
            "timestamp": "2025-08-18T06:00:00Z",
            "temperature_c": 30,
            "soil_moisture_pct": 26,
        },
    ]
    snapshot = analyze_assets(assets, rows)
    by_id = {a["asset_id"]: a for a in snapshot["assets"]}
    assert by_id["T"]["score"] is None
    assert by_id["T"]["sample_hours"] == 23
    assert by_id["EMPTY"]["band"] == "unknown"
    assert by_id["EMPTY"]["forecast"] == []
    assert (by_id["L"]["score"], by_id["L"]["indicator_count"]) == (50, 1)
    assert snapshot["history"][-1]["asset_count"] == 1
    assert snapshot["history"][-1]["score"] == 50


def test_stale_site_history_stays_out_of_latest_scores_and_baseline():
    assets = [SITE, {**SITE, "asset_id": "U"}]
    result = analyze_assets(
        assets, day_of_weather() + day_of_weather("U", "2025-08-19", 24)
    )
    old, current = result["assets"]
    assert old["band"] == "unknown" and old["observed_at"].startswith("2025-08-18")
    assert old["history"][0]["score"] == 50 and old["forecast"] == []
    assert current["score"] == 100
    assert result["forecast"][0]["asset_count"] == 1


def test_only_overhead_lines_get_sag_and_ice():
    assets = [SITE, {**SITE, "asset_id": "L", "asset_type": "distribution_line"}]
    rows = [
        {
            "asset_id": a["asset_id"],
            "timestamp": "2025-08-18T16:00:00Z",
            "temperature_c": 39,
            "solar_w_m2": 900,
            "wind_m_s": 1,
            "precip_mm_h": 0,
        }
        for a in assets
    ]
    transformer, line = analyze_assets(assets, rows)["assets"]
    assert transformer["score"] is None
    assert line["score"] == 100 and line["driver"] == "Conductor sag"
    assert line["standard"].startswith("IEEE 738")
    rows[1].update(temperature_c=0, precip_mm_h=5, wind_m_s=20, solar_w_m2=0)
    assert analyze_assets(assets, rows)["assets"][1]["driver"] == "Ice loading"


def test_seven_day_scenario_has_its_own_weather_and_dates():
    observed = day_of_weather(hot_hours=0)
    future = day_of_weather(start="2025-08-25", hot_hours=24)
    out = analyze_assets([SITE], observed, forecast_observations=future)
    assert out["assets"][0]["score"] == 0
    assert out["assets"][0]["forecast"] == [
        {"date": "2025-08-25", "score": 100, "driver": "Heat exposure"}
    ]
    with pytest.raises(ValueError, match="seven UTC days"):
        analyze_assets(
            [SITE], observed, forecast_observations=day_of_weather(start="2025-08-26")
        )


def test_hour_identity_is_utc_and_unique():
    rows = day_of_weather()[:1]
    with pytest.raises(ValueError, match="same UTC hour"):
        analyze_assets(
            [SITE], [*rows, {**rows[0], "timestamp": "2025-08-17T17:00:00-07:00"}]
        )


def test_demo_is_offline_with_real_scores_and_a_separate_forward_window():
    demo = demo_snapshot()
    assert len(demo["assets"]) == 48
    assert len(demo["history"]) == 30
    assert len(demo["forecast"]) == 7
    assert demo["history"][-1]["date"] < demo["forecast"][0]["date"]
    assert demo["forecast_method"] == "Synthetic weather scenario"
    assert {a["band"] for a in demo["assets"]} == {"low", "elevated", "high"}
    assert all(a["sample_hours"] == 24 and a["metrics"] for a in demo["assets"])
