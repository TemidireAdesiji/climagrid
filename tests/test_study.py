"""Synthetic as-of comparisons. No external data or field validation."""

import json
from copy import deepcopy
from datetime import timedelta

import pytest
from click.testing import CliRunner
from examples.corridor_study import synthetic

from climagrid.cli import main
from climagrid.context import canopy, wetness
from climagrid.corridors import corridors
from climagrid.operations.gridpoint import instant
from climagrid.study import compare


@pytest.fixture
def study():
    layer, data = synthetic()
    return corridors(json.dumps(layer).encode()), data


def test_canopy_vintage_and_nodata(study):
    lines, d = study
    case = d["cases"][0]
    site = case["sites"][0]
    t = instant(case["decision"])
    first = site["canopy"][0]
    later = dict(
        first,
        version="v2",
        available=(t + timedelta(hours=1)).isoformat(),
        pixels=[[100] * 3] * 3,
    )
    result = canopy(lines[0], [later, first], t, 10, "local easement")
    assert result["version"] == "synthetic-v1"
    assert 40 < result["cover_pct"] < 50 and result["valid_fraction"] == pytest.approx(
        1, abs=1e-5
    )
    assert len({round(r["cover_pct"], 3) for r in result["sensitivity"]}) == 3
    assert canopy(lines[0], [later], t, 10, "study") is None
    missing = canopy(lines[0], [dict(first, pixels=[[None] * 3] * 3)], t, 10, "study")
    assert missing["cover_pct"] is None and missing["valid_fraction"] == 0
    with pytest.raises(ValueError):
        canopy(lines[0], [first], t, 10, "")


def test_prior_only_and_local_priority(study):
    _, d = study
    case = d["cases"][0]
    records = case["sites"][0]["moisture"]
    t = instant(case["decision"])
    future = (t + timedelta(hours=2)).isoformat()
    records.extend(
        [
            dict(records[0], available=future, observed=future, value=0.9),
            dict(records[0], available=future, value=0.8),
            dict(records[0], source="SMAP L4", observed=t.isoformat(), value=0.7),
        ]
    )
    result = wetness(records, t)
    assert (
        result["value"] == 0.25 and result["days"] == 30 and result["percentile"] == 100
    )
    assert wetness(records[:30], t)["percentile"] is None
    assert wetness([dict(records[0], approved=False)], t) is None
    assert wetness(records[-1:], t)["source"] == "SMAP L4"


def test_splits_and_replay(study):
    lines, d = study
    c = d["cases"][0]
    future = "2028-01-01T00:00:00Z"
    for name in ("terrain", "baseline", "leaf"):
        rows = c["sites"][0][name]
        rows.append(dict(rows[0], version="later", available=future))
    c["weather"].append(dict(c["weather"][0], available=future, gusts={"A": 77}))
    result = compare(lines, d)["cases"][0]
    assert (
        result["holdout"] and result["phase"] == "evaluation" and result["common"] == 1
    )
    assert result["rows"][0]["gust"] == 23
    assert result["rows"][0]["context"]["terrain"]["version"] == "synthetic-v1"
    assert result["rows"][0]["context"]["leaf"]["version"] == "synthetic-v1"
    assert result["rows"][0]["baseline_version"] == "synthetic-v1"
    assert result["methods"]["gust_wetness_canopy"]["loss"] == 1
    assert result["methods"]["daily"]["selected"] == ["0002"]
    assert result["methods"]["gust"]["selected"] == ["0001"]
    assert result["methods"]["gust"]["bounds"] == [0, 1]
    c["visits"] = [dict(visited=c["storm_end"], asset_id="0001", actionable=True)]
    assert compare(lines, d)["cases"][0]["methods"]["gust"]["bounds"] == [1, 1]
    with pytest.raises(ValueError):
        compare(lines, dict(d, split="2027-01-12T21:00:00Z"))
    old = deepcopy(c)
    old.update(
        decision="2026-12-10T18:00:00Z",
        storm_start="2026-12-11T18:00:00Z",
        storm_end="2026-12-12T18:00:00Z",
    )
    d["cases"].append(old)
    with pytest.raises(ValueError):
        compare(lines, d)
    old.update(storm="older")
    assert len(compare(lines, d)["cases"]) == 1
    old.update(region="East")
    assert compare(lines, d)["cases"][1]["phase"] == "train"


def test_research_cli(tmp_path):
    layer, data = synthetic()
    files = [tmp_path / f for f in ("line.geojson", "study.json", "output.json")]
    files[0].write_text(json.dumps(layer))
    files[1].write_text(json.dumps(data))
    args = [
        "corridors",
        "--lines",
        str(files[0]),
        "--study",
        str(files[1]),
        "--output",
        str(files[2]),
    ]
    run = CliRunner().invoke(main, args)
    assert run.exit_code == 0, run.output
    assert (
        json.loads(files[2].read_text())["geometry"]["0001"]["original"]
        == layer["features"][0]["geometry"]
    )
    assert CliRunner().invoke(main, args).exit_code != 0
