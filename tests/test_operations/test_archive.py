"""Offline interval and migration contract."""

import json
import sqlite3
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from climagrid.operations import store
from climagrid.operations.archive import Archive
from climagrid.operations.gridpoint import instant, parse, window

T = instant("2027-01-12T19:00:00Z")
H = timedelta(hours=1)
CELL = "AAA/1,2"


def grid():
    return {
        "properties": {
            "windGust": {
                "uom": "wmoUnit:km_h-1",
                "values": [
                    {"validTime": "2027-01-12T19:00:00+00:00/PT3H", "value": 82.8},
                    {"validTime": "2027-01-12T23:00:00+01:00/PT1H", "value": None},
                    {"validTime": "2027-01-12T23:00:00Z/PT1H", "value": 0},
                ],
            },
            "quantitativePrecipitation": {"values": [{"value": 55}]},
        }
    }


def test_interval_contract():
    payload = grid()
    props = payload["properties"]
    props["windSpeed"] = {
        "uom": "wmoUnit:m_s-1",
        "values": [dict(props["windGust"]["values"][0], value=4)],
    }
    props["windGust"]["values"].append(props["windGust"]["values"][0])
    issued, rows = parse(payload)
    assert issued is None and len(rows) == 4
    w = window(rows, T, T + 3 * H)
    assert w["complete"] and w["peak"] == 23 and w["hours"] == 3 and w["intervals"] == 1
    assert window(rows, T, T + 3 * H, "windSpeed")["peak"] == 4
    assert window(rows, T + 3 * H, T + 4 * H)["peak"] is None
    assert window(rows, T + 4 * H, T + 5 * H)["peak"] == 0
    assert window(rows, T + H, T + 5 * H)["possible"] == 23
    assert window(rows, T + H, T + 5 * H)["unknown"] == 3
    props["windGust"]["values"].append(
        {"validTime": "2027-01-12T20:00:00Z/PT1H", "value": 1}
    )
    assert window(parse(payload)[1], T, T + 3 * H)["flags"] == ["conflict"]
    props["windSpeed"]["uom"] = "unknown"
    with pytest.raises(ValueError, match="Unsupported windSpeed"):
        parse(payload)


@pytest.mark.parametrize("stamp", ["2027-03-14T06:00:00Z", "2027-11-07T05:00:00Z"])
def test_dst_support(stamp):
    t = instant(stamp).astimezone(ZoneInfo("America/New_York"))
    data = grid()
    data["properties"]["windGust"]["values"] = [
        {"validTime": stamp + "/PT3H", "value": 0}
    ]
    assert window(parse(data)[1], t, instant(t) + 3 * H)["hours"] == 3


def test_migration_rollback_and_replay(tmp_path, monkeypatch):
    path = tmp_path / "operations.sqlite3"
    backup = tmp_path / "backup"
    with sqlite3.connect(backup) as old, sqlite3.connect(path) as db:
        old.executescript(Path(__file__).with_name("legacy.sql").read_text())
        old.execute("INSERT INTO workspace(key) VALUES('w')")
        old.execute(
            "INSERT INTO inspection VALUES('w','demo','DL-107','complete','kept','2025-08-18',NULL)"
        )
        old.commit()
        old.backup(db)
    with monkeypatch.context() as m:
        m.setattr(store, "SCHEMA", store.SCHEMA + "INVALID;")
        with pytest.raises(sqlite3.Error):
            store.WorkspaceStore(tmp_path)
        with sqlite3.connect(path) as db:
            assert not db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='mapping'"
            ).fetchone()
    s = store.WorkspaceStore(tmp_path)
    other, _ = s.session(None)
    assert any(a["note"] == "kept" for a in s.snapshot("w")["assets"])
    with s.connect() as db:
        a = Archive(db, "w")
        m1 = a.locate("0001", "geom", CELL, T)
        v = a.remember(CELL, grid(), T)
        a.record(CELL, T, 200, v)
        assert a.remember(CELL, grid(), T + H) == v
        a.record(CELL, T + H, 304)
        assert a.last(CELL, T + H)["version"] == v
        frozen = a.freeze(
            T, "America/New_York", T, T + 3 * H, {"0001": m1}, [v], ["0001"], {}, "1"
        )
        assert m1 != a.locate("0001", "moved", CELL, T + H)
        for i in range(1, 15):
            payload = grid()
            payload["properties"]["updateTime"] = (T + i * H).isoformat()
            a.remember(CELL, payload, T + i * H)
            a.prune(CELL)
        assert len(a.runs(CELL, T + 20 * H)) == 9
        assert a.runs(CELL, T)[0]["id"] == v
        assert (
            json.loads(
                db.execute(
                    "SELECT payload FROM grid_version WHERE id=?", (v,)
                ).fetchone()[0]
            )
            == grid()
        )
    with pytest.raises(ValueError), s.connect() as db:
        Archive(db, "w").locate("0001", "failed", "B", T)
        Archive(db, "w").remember(CELL, {}, T)
    s = store.WorkspaceStore(tmp_path)
    with s.connect() as db:
        assert Archive(db, "w").mapping("0001")["geometry"] == "moved"
        assert Archive(db, "w").read(frozen["id"]) == frozen
        with pytest.raises(ValueError):
            Archive(db, other).read(frozen["id"])
        db.execute("INSERT INTO expiry VALUES(?,0)", (other,))
        Archive(db, other).remember(CELL, grid(), T)
    s.expire()
    s.reset("w")
    with s.connect() as db:
        for table in ["grid_version", "review", "attempt", "mapping", "review_run"]:
            assert not db.execute(f"SELECT * FROM {table}").fetchall()
    with sqlite3.connect(backup) as old, sqlite3.connect(path) as db:
        old.backup(db)
        assert db.execute("SELECT note FROM inspection").fetchone()[0] == "kept"
        assert not db.execute(
            "SELECT * FROM sqlite_master WHERE name='review'"
        ).fetchone()
