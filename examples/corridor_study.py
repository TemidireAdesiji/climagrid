"""Create two synthetic lines and local research inputs in a new directory."""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pyproj import Transformer


def synthetic() -> tuple[dict, dict]:
    """Build a complete offline study with one intentional canopy gap."""
    project = Transformer.from_crs(32610, 4326, always_xy=True)
    t = datetime(2027, 1, 12, 19, tzinfo=timezone.utc)
    h = timedelta(hours=1)
    start, end = (t + h).isoformat(), (t + 4 * h).isoformat()
    meta = {
        "version": "synthetic-v1",
        "observed": (t - h).isoformat(),
        "available": t.isoformat(),
    }
    layer = {"type": "FeatureCollection", "features": []}
    sites = []
    for i in range(2):
        aid = f"000{i + 1}"
        x, y = 600000 + i * 300, 5200000
        coords = [list(project.transform(x, y)), list(project.transform(x + 30, y))]
        layer["features"].append(
            dict(
                type="Feature",
                properties={"asset_id": aid},
                geometry={"type": "LineString", "coordinates": coords},
            )
        )
        moisture = []
        for j in range(31):
            day = (t - h - j * 24 * h).isoformat()
            moisture.append(
                dict(
                    meta,
                    observed=day,
                    available=day,
                    source="local",
                    approved=True,
                    series_id=aid,
                    unit="m³/m³",
                    depth_cm=[0, 5],
                    support="Synthetic point",
                    value=0.1 + 0.005 * (j if i else 30 - j),
                )
            )
        sites.append(
            dict(
                asset_id=aid,
                baseline=[
                    dict(meta, utility_rank=i + 1, score=40 + 10 * i, wind_speed=6 + i)
                ],
                moisture=moisture,
                width_m=10,
                rationale="Synthetic 20 m right-of-way centred on the line",
                canopy=[
                    dict(
                        meta,
                        source="NLCD synthetic",
                        year=2021,
                        resolution_m=30,
                        crs="EPSG:32610",
                        origin=[x - 30, y + 45],
                        pixels=[
                            [20, 30, 40],
                            [20, None if i else 50, 40],
                            [20, 30, 40],
                        ],
                    )
                ],
                terrain=[
                    dict(
                        meta,
                        source="USGS synthetic",
                        support="10 m",
                        slope_deg=4,
                        aspect_deg=210,
                        elevation_m=400,
                    )
                ],
                leaf=[
                    dict(
                        meta, source="local", state="leaf-off", support="Synthetic plot"
                    )
                ],
            )
        )
    weather = dict(
        meta, start=start, end=end, bounds={"A": [-125, 45, -118, 49]}, gusts={"A": 23}
    )
    case = dict(
        decision=t.isoformat(),
        storm_start=start,
        storm_end=end,
        cutoff=(t + 72 * h).isoformat(),
        region="West",
        storm="synthetic-01",
        sites=sites,
        weather=[weather],
    )
    return layer, dict(
        capacity=1, split="2027-01-01T00:00:00Z", holdout=["West"], cases=[case]
    )


if __name__ == "__main__":
    path = Path(sys.argv[1])
    path.mkdir(parents=True, exist_ok=False)
    layer, study = synthetic()
    (path / "lines.geojson").write_text(json.dumps(layer))
    (path / "study.json").write_text(json.dumps(study))
