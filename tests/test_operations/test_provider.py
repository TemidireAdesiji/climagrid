"""Deterministic transport, freshness, consent and scale tests."""

import time
import tracemalloc

import pytest
import requests
from fastapi.testclient import TestClient
from tests.test_operations.grid_fixture import HEAD, T, point, response, wind

from climagrid.operations.archive import Archive, fingerprint
from climagrid.operations.gridpoint import utc
from climagrid.operations.provider import H, Provider, candidates
from climagrid.operations.server import create_app
from climagrid.operations.store import WorkspaceChanged, WorkspaceStore


def sites(path, n):
    s = WorkspaceStore(path)
    k = s.local_session()
    assets = [
        dict(
            asset_id=f"private{i}",
            name="private",
            lat=40 + i / 10000,
            lon=-120,
            asset_type="overhead_line",
        )
        for i in range(n)
    ]
    s.import_records(k, assets, kind="assets")
    return s, k, fingerprint(candidates(assets))


@pytest.mark.parametrize("unique", [False, True])
def test_scale(tmp_path, unique):
    s, k, approval = sites(tmp_path, 1000)
    counts = [0, 0]

    def get(url, **kwargs):
        assert "private" not in url + str(kwargs)
        assert (
            not kwargs["allow_redirects"]
            and "ClimaGrid" in kwargs["headers"]["User-Agent"]
        )
        if "/points/" in url:
            counts[0] += 1
            return point(counts[0] if unique else 1)
        counts[1] += 1
        return wind()

    p = Provider(s, lambda: T, get)
    tracemalloc.start()
    t = time.perf_counter()
    p.refresh(k, approval)
    runtime = time.perf_counter() - t
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    with s.connect() as db:
        intervals = db.execute(
            "SELECT sum(json_array_length(intervals)) FROM grid_version"
        ).fetchone()[0]
    print(
        "scale", unique, round(runtime, 3), round(peak / 1024**2, 2), intervals, counts
    )
    assert counts == [1000, 1000 if unique else 1]
    assert intervals == 72 * counts[1]


def test_consent_cache_partial_late_schedule_and_restart(tmp_path):
    s, k, approval = sites(tmp_path, 2)
    site = "private0"

    def obs(day):
        return [
            dict(
                asset_id=site,
                timestamp=f"2027-01-{day}T12:00:00Z",
                soil_moisture_pct=40,
            )
        ]

    s.import_records(k, obs(10), kind="weather")
    s.import_records(k, obs(11), kind="forecast")
    now = T
    calls = []
    replies = [
        point(1),
        point(1),
        wind(),
        response({}, 304),
        wind(T - H),
        requests.Timeout(),
        requests.Timeout(),
        requests.Timeout(),
        point(2),
        point(3),
        wind(),
        response({}, 404),
    ]

    def get(url, **kwargs):
        calls.append((url, kwargs))
        r = replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    p = Provider(s, lambda: now, get, lambda _: None)
    with pytest.raises(WorkspaceChanged):
        p.refresh(k, "bad")
    assert not calls
    p.configure(k, approval, 60, 2)
    p.refresh(k, approval)
    assert len(calls) == 3 and p.describe(k)["start"] == utc(T)
    now += H
    p.tick(k)
    assert calls[-1][1]["headers"]["If-None-Match"] == "abc"
    p = Provider(WorkspaceStore(tmp_path), lambda: now, get, lambda _: None)
    p.tick(k)
    assert len(calls) == 4
    with p.lock, pytest.raises(WorkspaceChanged):
        p.refresh(k, approval)
    p.refresh(k, approval)
    assert p.describe(k)["cells"][0]["issued"] == utc(T)
    now += 2 * H
    p.refresh(k, approval)
    c = p.describe(k)["cells"][0]
    assert (
        c["state"] == "last good"
        and c["error"] == "Timeout"
        and c["success"] == utc(T + H)
    )
    assert s.snapshot(k)["forecast_method"] == "Imported weather forecast"
    p.configure(k, None, None, None)
    now += 168 * H
    p.tick(k)
    p.refresh(k, approval)
    assert not replies
    assert p.describe(k)["cells"][1]["error"] == "HTTP 404"
    with s.connect() as db:
        assert Archive(db, k).mapping(site)["cell"] == "AAA/2,2"
        assert len(Archive(db, k).runs("AAA/1,2", now)) == 2


def test_rate_limit_and_restricted_link(tmp_path):
    s, k, approval = sites(tmp_path, 1)
    delays = []
    replies = [
        response(
            {
                "properties": {
                    "forecastGridData": "https://other.example/gridpoints/AAA/1,2"
                }
            }
        ),
        response({}, 429, **{"Retry-After": "3"}),
        point(1),
        response({}, 429, **{"Retry-After": "300"}),
    ]
    p = Provider(s, lambda: T, lambda *a, **kw: replies.pop(0), delays.append)
    p.refresh(k, approval)
    assert p.describe(k)["failures"]
    p.refresh(k, approval)
    p.refresh(k, approval)
    assert delays == [3] and p.describe(k)["retry"] == utc(T + H / 12)


@pytest.mark.parametrize("public", [False, True])
def test_disabled_without_workstation(tmp_path, public):
    with TestClient(create_app(tmp_path, public_demo=public), headers=HEAD) as client:
        assert client.post("/api/nws/refresh", json={}).status_code in (403, 404, 405)


def test_mapping_versions_even_within_rounded_location_and_missing_issue(tmp_path):
    s, k, approval = sites(tmp_path, 1)

    def get(url, **kw):
        if "/points/" in url:
            return point(1)
        payload = wind().json()
        del payload["properties"]["updateTime"]
        return response(payload)

    p = Provider(s, lambda: T, get)
    p.configure(k, approval, None, 6)
    p.refresh(k, approval)
    assert p.describe(k)["cells"][0]["state"] == "unknown"
    s.import_records(
        k, [dict(asset_id="private0", lat=40.000001, lon=-120)], kind="assets"
    )
    p.refresh(k, p.describe(k)["approval"])
    with s.connect() as db:
        assert db.execute("SELECT count(*) FROM mapping").fetchone()[0] == 2


def test_disabling_age_policy_disarms_rule_and_expires_episode(tmp_path):
    from climagrid.operations.review import Plan, freeze

    s, k, approval = sites(tmp_path, 1)
    p = Provider(
        s, lambda: T, lambda url, **kw: point(1) if "/points/" in url else wind()
    )
    p.configure(k, approval, None, 6)
    p.refresh(k, approval)
    with s.connect() as db:
        freeze(Archive(db, k), T, Plan(threshold=20))
    p.configure(k, None, None, None)
    with s.connect() as db:
        assert not db.execute("SELECT * FROM watch_rule").fetchone()
        assert db.execute("SELECT closed FROM episode").fetchone()[0] is not None
