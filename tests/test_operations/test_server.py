import csv
import io

import pandas as pd
import pytest
import requests

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from climagrid.operations.imports import MAX_FILE_BYTES
from climagrid.operations.server import create_app
from climagrid.sources.nasa_power import NasaPowerAdapter

HEADERS = {"X-ClimaGrid-Request": "workspace"}
EQUIPMENT = "asset_id,lat,lon,asset_type,name\nT,47,-120,transformer,Test bank\n"
WEATHER = "asset_id,timestamp,soil_moisture_pct\nT,2025-08-18T14:00:00Z,40\n"


@pytest.fixture
def app(tmp_path):
    return create_app(tmp_path)


@pytest.fixture
def client(app):
    with TestClient(app, headers=HEADERS) as test_client:
        yield test_client


def upload(client, kind, data):
    return client.post(
        "/api/import/" + kind, files={"file": ("register.csv", data, "text/csv")}
    )


def test_session_isolation_demo_separation_and_atomic_upsert(client, app):
    demo = client.get("/api/workspace").json()
    assert demo["mode"] == "demo" and len(demo["assets"]) == 48
    assert any(a["status"] == "scheduled" for a in demo["assets"])
    assert "HttpOnly" in TestClient(app).get("/api/workspace").headers["set-cookie"]
    result = upload(client, "assets", EQUIPMENT).json()
    assert result["mode"] == "utility" and result["assets"][0]["score"] is None
    assert upload(client, "weather", WEATHER).json()["assets"][0]["score"] == 100
    invalid = "asset_id,lat,lon\nB,46,-120\nC,400,-119\n"
    response = upload(client, "assets", invalid)
    assert response.status_code == 422 and "Row 3" in response.json()["detail"]
    moved = upload(client, "assets", EQUIPMENT.replace("47,-120", "47,-121"))
    assert moved.status_code == 422
    snapshot = client.get("/api/workspace").json()
    assert [a["asset_id"] for a in snapshot["assets"]] == ["T"]
    assert (
        upload(client, "weather", WEATHER.replace("Z,40", "Z,12")).json()["assets"][0][
            "score"
        ]
        == 0
    )
    assert (
        client.post("/api/workspace/select", json={"mode": "demo"}).json()["assets"]
        == demo["assets"]
    )
    with TestClient(app, headers=HEADERS) as other:
        assert (
            other.post("/api/workspace/select", json={"mode": "utility"}).json()[
                "assets"
            ]
            == []
        )


def test_forecast_import_effective_dates_and_reset(client):
    upload(client, "assets", EQUIPMENT)
    assert upload(client, "forecast", WEATHER).status_code == 422
    upload(client, "weather", WEATHER)
    future = WEATHER.replace("08-18", "08-20").replace("Z,40", "Z,26")
    snapshot = upload(client, "forecast", future).json()
    assert snapshot["forecast_method"] == "Imported weather forecast"
    assert snapshot["forecast"][0]["score"] == 50
    assert snapshot["assets"][0]["score"] == 100
    assert (
        upload(client, "forecast", future.replace("08-20", "08-26")).status_code == 422
    )
    assert client.get("/api/workspace").json()["forecast"] == snapshot["forecast"]
    newer = upload(client, "weather", WEATHER.replace("08-18", "08-19")).json()
    assert newer["forecast_method"] == "Persistence baseline"


def test_inspection_conflict_history_and_exports(client):
    equipment = EQUIPMENT.replace("T,47", "../a/b,47").replace(
        "Test bank", "<training bank>"
    )
    upload(client, "assets", equipment)
    upload(client, "weather", WEATHER.replace("T,2025", "../a/b,2025"))
    patch = {
        "asset_id": "../a/b",
        "mode": "utility",
        "status": "scheduled",
        "note": "=field note",
        "planned_date": "2025-08-24",
        "previous_update": None,
    }
    saved = client.patch("/api/inspections", json=patch)
    assert saved.status_code == 200
    record = saved.json()["assets"][0]
    assert (
        record["planned_date"] == "2025-08-24"
        and record["events"][0]["note"] == "=field note"
    )
    assert client.patch("/api/inspections", json=patch).status_code == 409
    query = "?scope=scheduled&mode=utility"
    csv_file = client.get("/api/reports/maintenance.csv" + query)
    row = list(csv.DictReader(io.StringIO(csv_file.text)))[0]
    assert float(row["lon"]) == -120.0
    assert row["note"] == "'=field note" and row["outlook_peak_date"] == "2025-08-19"
    brief = client.get("/api/reports/maintenance.html" + query)
    assert "&lt;training bank&gt;" in brief.text and "<training bank>" not in brief.text
    assert brief.headers["cache-control"] == "no-store"
    client.post("/api/workspace/select", json={"mode": "demo"})
    assert client.get("/api/reports/maintenance.csv" + query).status_code == 409
    assert (
        client.patch(
            "/api/inspections",
            json={**patch, "previous_update": record["inspection_updated_at"]},
        ).status_code
        == 409
    )
    client.post("/api/workspace/select", json={"mode": "utility"})
    saved = client.patch(
        "/api/inspections",
        json={
            **patch,
            "previous_update": record["inspection_updated_at"],
            "status": "complete",
        },
    )
    record = saved.json()["assets"][0]
    assert record["planned_date"] is None and len(record["events"]) == 2


def test_missing_change_header_and_oversized_import_are_rejected(app, client):
    with TestClient(app) as unmarked:
        assert upload(unmarked, "assets", EQUIPMENT).status_code == 403
    response = upload(client, "assets", b"x" * (MAX_FILE_BYTES + 70000))
    assert response.status_code == 413
    assert upload(client, "assets", "asset_id,lat,lon\nT,nan,0").status_code == 422


def test_explicit_public_weather_request_uses_selected_location_and_preserves_local_fields(
    client, monkeypatch
):
    upload(client, "assets", EQUIPMENT)
    upload(
        client, "weather", "asset_id,timestamp,temperature_c\nT,2025-08-18T14:00:00Z,39"
    )
    calls = []

    def mocked(self, lat, lon, start_dt, end_dt):
        calls.append((lat, lon, start_dt.date(), end_dt.date()))
        return pd.DataFrame(
            {
                "timestamp": pd.date_range(
                    "2025-08-18", periods=24, freq="h", tz="UTC"
                ),
                "nasa_temperature_2m": [25] * 24,
                "nasa_wind_speed_10m": [3] * 24,
            }
        )

    monkeypatch.setattr(NasaPowerAdapter, "fetch_point", mocked)
    body = {"asset_id": "T", "end_date": "2025-08-18"}
    response = client.post("/api/weather/nasa-power", json=body)
    assert response.status_code == 200
    asset = response.json()["assets"][0]
    assert len(calls) == 1 and calls[0][:2] == (47, -120)
    assert asset["score"] == 4 and asset["sample_hours"] == 24
    assert asset["source"] == "NASA POWER, Weather CSV"

    def unavailable(*args):
        raise requests.ConnectionError

    monkeypatch.setattr(NasaPowerAdapter, "fetch_point", unavailable)
    assert client.post("/api/weather/nasa-power", json=body).status_code == 502
    assert client.get("/api/workspace").json()["assets"][0] == asset


def test_report_pdf_if_renderer_installed(client):
    snapshot = client.get("/api/workspace").json()
    response = client.get("/api/reports/maintenance.pdf?scope=scheduled&mode=demo")
    if snapshot["pdf_available"]:
        assert (
            response.content.startswith(b"%PDF")
            and response.headers["content-type"] == "application/pdf"
        )
    else:
        assert response.status_code == 503


def test_workstation_resumes_in_a_new_browser_and_from_the_same_directory(tmp_path):
    app = create_app(tmp_path, local_workspace=True)
    with TestClient(app, base_url="http://localhost", headers=HEADERS) as first:
        assert (
            upload(first, "assets", EQUIPMENT).json()["storage_mode"] == "workstation"
        )
    restarted = create_app(tmp_path, local_workspace=True)
    with TestClient(restarted, base_url="http://127.0.0.1") as second:
        assert second.get("/api/workspace").json()["assets"][0]["asset_id"] == "T"
    with TestClient(restarted, base_url="http://untrusted.example") as blocked:
        assert blocked.get("/api/workspace").status_code == 400


def test_offline_utility_basemap_reads_tms_rows_and_stays_local(tmp_path):
    import sqlite3
    from contextlib import closing

    archive = tmp_path / "territory.mbtiles"
    with closing(sqlite3.connect(archive)) as db:
        db.executescript("""
            CREATE TABLE metadata(name, value);
            INSERT INTO metadata VALUES ('format','png'), ('name','Training territory'), ('attribution','<b>Pilot</b> GIS');
            CREATE TABLE tiles(zoom_level, tile_column, tile_row, tile_data);
            INSERT INTO tiles VALUES (3,1,2,X'89504E47');
        """)
    with pytest.raises(ValueError, match="local-workspace"):
        create_app(tmp_path, basemap_path=archive)
    app = create_app(tmp_path, local_workspace=True, basemap_path=archive)
    with TestClient(app, base_url="http://localhost", headers=HEADERS) as operator:
        assert operator.get("/api/workspace").json()["basemap"] is None
        result = upload(operator, "assets", EQUIPMENT)
        assert result.json()["basemap"]["credit"] == "Pilot GIS"
        assert operator.get("/api/basemap/3/1/5").content == bytes.fromhex("89504E47")
        assert operator.get("/api/basemap/3/1/2").status_code == 204
        assert operator.get("/api/basemap/30/1/5").status_code == 204
