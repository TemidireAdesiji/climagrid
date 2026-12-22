from zoneinfo import ZoneInfo

import pytest
from tests.test_operations.grid_fixture import T

from climagrid.operations.archive import Archive
from climagrid.operations.gridpoint import instant, utc
from climagrid.operations.imports import ImportProblem
from climagrid.operations.provider import H, Provider
from climagrid.operations.reports import gust_brief
from climagrid.operations.review import Plan, freeze
from climagrid.operations.store import WorkspaceStore

CELL = "AAA/1,2"


def add(a, t, v, duration=3, cell=CELL):
    data = {
        "properties": {
            "updateTime": utc(t),
            "windGust": {
                "uom": "wmoUnit:km_h-1",
                "values": [{"validTime": utc(T) + f"/PT{duration}H", "value": v}],
            },
        }
    }
    version = a.remember(cell, data, t)
    a.record(cell, t, 200, version)
    return version


@pytest.fixture
def archive(tmp_path):
    s = WorkspaceStore(tmp_path)
    k = s.local_session()
    s.import_records(
        k,
        [
            dict(
                asset_id=f"000{i}",
                lat=40,
                lon=-120,
                name="<example>",
                asset_type="overhead_line",
            )
            for i in (2, 3, 1)
        ],
        kind="assets",
    )
    Provider(s, lambda: T).configure(k, None, None, 6)
    with s.connect() as db:
        a = Archive(db, k)
        for i in (1, 2, 3):
            a.locate(
                f"000{i}", "40.0000,-120.0000", CELL if i != 3 else "AAA/2,2", T - 3 * H
            )
        add(a, T - H, 64.8)
        add(a, T, None, cell="AAA/2,2")
        yield a


def test_worked_case_and_episode(archive):
    a = archive
    plan = Plan(hours=3, capacity=1, zone="America/New_York", threshold=20)
    assert freeze(a, T, plan)["rows"][0]["reason"] == "No previous run"
    add(a, T, 82.8)
    d = freeze(a, T, plan)
    assert d["selected"] == ["0001"] and d["ties"] == ["0001", "0002"]
    assert [r["change"] for r in d["rows"]] == [5, 5, None]
    assert [r["peak"] for r in d["rows"]] == [23, 23, None]
    assert [r["prior"] for r in d["rows"]] == [18, 18, None]
    assert d["rows"][2]["unknown"] == 3
    assert d["events"][0]["new"] and d["events"][0]["ids"] == d["ties"]
    assert not any(e["new"] for e in freeze(a, T, plan)["events"])
    brief = gust_brief(d)
    assert (
        "14:00:00-05:00" in brief
        and "17:00:00-05:00" in brief
        and "18 → 23 (+5)" in brief
    )
    assert "<example>" not in brief
    add(a, T, None)
    assert all(e["state"] == "Unknown" for e in freeze(a, T, plan)["events"])
    assert a.db.execute("SELECT closed FROM episode").fetchone()[0] is None
    add(a, T, 0)
    assert freeze(a, T, plan)["events"][0]["state"] == "Below threshold"
    assert a.db.execute("SELECT closed FROM episode").fetchone()[0]
    add(a, T, 72)
    assert freeze(a, T, plan)["events"][0]["new"]
    assert not freeze(a, T, Plan(hours=3, threshold=20, operator=">"))["events"][0][
        "new"
    ]
    assert gust_brief(a.read(d["id"])) == brief


def test_partial_stale_remap_overrides(archive):
    a = archive
    plan = Plan(hours=3, threshold=1)
    add(a, T, 108, 1)
    d = freeze(a, T, plan)
    assert (
        not d["selected"]
        and d["rows"][0]["peak"] == 30
        and d["rows"][0]["unknown"] == 2
    )
    assert all(e["state"] == "Unknown" for e in d["events"])
    add(a, T, 72)
    assert freeze(a, T, plan)["rows"][0]["reason"] == "Incomplete previous window"
    a.locate("0001", "40.0000,-120.0000", "AAA/2,2", T)
    a.locate("0001", "40.0000,-120.0000", CELL, T)
    d = freeze(a, T, Plan(hours=3, capacity=1, overrides={"0003": "Access"}))
    assert d["selected"] == ["0003"]
    add(a, T - H * 10, 200)
    a.db.execute("UPDATE refresh_policy SET age=0.5")
    a.record(CELL, T, 200, d["rows"][0]["version"])
    later = freeze(a, T + H, plan)
    assert later["rows"][0]["state"] == "stale" and not later["selected"]
    a.db.execute("UPDATE refresh_policy SET age=NULL")
    with pytest.raises(ImportProblem):
        freeze(a, T, plan)


def test_dst_and_remapping(archive):
    a = archive
    t = instant("2027-11-07T05:00:00Z")
    doc = freeze(a, t, Plan(hours=1, zone="America/New_York"))
    zone = ZoneInfo(doc["zone"])
    local = [instant(doc[k]).astimezone(zone) for k in ("start", "end")]
    assert [x.hour for x in local] == [1, 1] and local[0].utcoffset() != local[
        1
    ].utcoffset()
    add(a, T, 82.8)
    a.locate("0001", "40.0000,-120.0000", "AAA/3,2", T)
    a.locate("0001", "40.0000,-120.0000", CELL, T)
    assert freeze(a, T, Plan(hours=3))["rows"][0]["reason"] == "Cell remapped"
