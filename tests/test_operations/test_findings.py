import json

import pytest
from tests.test_operations.grid_fixture import H, T

from climagrid.exchange import exposure_geojson, reconcile_points
from climagrid.operations.archive import Archive
from climagrid.operations.findings import Design, Visit, append, evaluate
from climagrid.operations.imports import ImportProblem
from climagrid.operations.store import WorkspaceStore

IDS = [f"{i:04}" for i in range(1, 11)]
UTILITY = IDS[:5]
CG = IDS[:3] + IDS[5:7]


@pytest.fixture
def archive(tmp_path):
    s = WorkspaceStore(tmp_path)
    k = s.local_session()
    with s.connect() as db:
        yield Archive(db, k)


def freeze(a, design=None, selected=None):
    return a.freeze(
        T,
        "UTC",
        T,
        T + 3 * H,
        {},
        [],
        IDS,
        {},
        "1",
        capacity=5,
        rows=[dict(complete=True) for _ in IDS],
        selected=selected or CG,
        overrides={},
        design=(design or Design(utility=UTILITY)).lock(T, IDS, 5),
    )


def visit(a, d, i, status=None, when=T, ref=None):
    return append(
        a,
        d,
        Visit(
            asset_id=IDS[i - 1],
            status=status or ("actionable" if i in {1, 4, 6, 7} else "no_action"),
            category="example",
            source="fixture",
            minutes=10,
            visited=when,
            supersedes=ref,
            note="private",
        ),
        max(when, T),
    )


def test_overlap_corrections_and_windows(archive):
    a = archive
    d = freeze(a)
    assert evaluate(a, d, T)["utility"]["unknown"] == 5
    for i in range(1, 7):
        visit(a, d, i)
    uid = visit(a, d, 7, "inaccessible")
    visit(a, d, 8)
    visit(a, d, 2, "actionable", T + H)
    visit(a, d, 3, "actionable", T - H)
    visit(a, d, 3, "actionable", T + 168 * H)
    x = evaluate(a, d, T)
    assert x["union"]["visits"] == 7 and x["overlap"] == 3
    assert x["climagrid"]["bounds"] == [0.4, 0.6] and x["difference"] is None
    assert x["climagrid"]["verified"] == 4 and x["outside"]["selected"] == 1
    visit(a, d, 7, ref=uid)
    x = evaluate(a, d, T + 200 * H)
    assert x["difference"] == pytest.approx(0.2)
    assert x["utility"]["bounds"] == [0.4, 0.4] and x["climagrid"]["bounds"] == [
        0.6,
        0.6,
    ]
    assert x["union"]["repeats"] == 1 and x["union"]["minutes"] == 80
    assert any(e["id"] == uid for e in x["events"])
    with pytest.raises(ImportProblem):
        visit(a, d, 7, ref=uid)


def test_sample_and_underfill(archive):
    a = archive
    with pytest.raises(ImportProblem):
        Design(probabilities={IDS[0]: 0}).lock(T, IDS, 5)
    with pytest.raises(ImportProblem):
        Design(utility=["0001", "0001"]).lock(T, IDS, 5)
    d = freeze(
        a,
        Design(utility=UTILITY, probabilities=dict.fromkeys(IDS, 0.5), sampled=IDS[:2]),
        CG[:3],
    )
    visit(a, d, 1)
    assert "estimate" not in evaluate(a, d, T)["utility"]
    visit(a, d, 2)
    x = evaluate(a, d, T)
    assert x["utility"]["estimate"] == 0.4
    assert x["climagrid"]["estimate"] == pytest.approx(2 / 3)
    assert x["climagrid"]["underfill"] and x["utility"]["standard_error"] > 0
    assert x["paired_interval"] is None


def test_feeder_pairing(archive):
    a = archive
    d = freeze(a, Design(utility=UTILITY, feeders={i: i for i in IDS}), IDS[5:])
    for i in range(1, 11):
        visit(a, d, i)
    assert len(evaluate(a, d, T)["paired_interval"]) == 2


def test_disposable_gis_copy(tmp_path):
    s = WorkspaceStore(tmp_path)
    k = s.local_session()
    s.import_records(
        k, [dict(asset_id=i, lat=40, lon=-120) for i in IDS[:2]], kind="assets"
    )
    snap = s.snapshot(k)
    snap["assets"][0]["note"] = "secret"
    exported = exposure_geojson(snap)
    assert "secret" not in exported
    layer = json.loads(exported)
    f = layer["features"]
    f.extend(
        [
            f[0],
            dict(f[1], properties={"asset_id": "0009"}),
            dict(f[0], properties={"asset_id": 1}),
        ]
    )
    path = tmp_path / "copy.geojson"
    path.write_text(json.dumps(layer))
    assert reconcile_points(path.read_bytes(), IDS[:3]) == dict(
        matched=["0002"],
        duplicates=["0001"],
        unmatched=["0009"],
        invalid_rows=[5],
        missing=["0003"],
    )


def test_restart_isolation_and_reset(tmp_path):
    s = WorkspaceStore(tmp_path)
    key = s.local_session()
    other, _ = s.session(None)
    with s.connect() as db:
        a = Archive(db, key)
        d = freeze(a)
        visit(a, d, 1)
    s = WorkspaceStore(tmp_path)
    with s.connect() as db:
        a = Archive(db, key)
        assert evaluate(a, a.read(d["id"]), T)["union"]["verified"] == 1
        with pytest.raises(ValueError):
            Archive(db, other).read(d["id"])
        assert not evaluate(Archive(db, other), d, T)["events"]
    s.reset(key)
    with s.connect() as db:
        assert not db.execute("SELECT * FROM visit").fetchall()
