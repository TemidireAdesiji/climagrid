"""Fixed-budget, offline storm replay. Descriptive orders only, no fitted model."""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from .context import descriptors, vintage
from .corridors import Corridor, assignment
from .operations.archive import fingerprint
from .operations.gridpoint import instant, utc

# Later columns are explicit tie-breakers in this exploratory comparison.
ORDERS = {
    "utility": ("utility_rank",),
    "daily": ("score",),
    "simple_weather": ("wind_speed",),
    "gust": ("gust",),
    "gust_wetness": ("gust", "wetness"),
    "gust_wetness_canopy": ("gust", "wetness", "canopy"),
    "gust_wetness_canopy_season": ("gust", "wetness", "canopy", "season"),
}


def _order(rows: list[dict], keys: tuple[str, ...], capacity: int) -> dict:
    qualified = [r for r in rows if all(r[k] is not None for k in keys)]

    def sort_key(r: dict) -> tuple:
        return (*(r[k] if k == "utility_rank" else -r[k] for k in keys), r["asset_id"])

    ids = [r["asset_id"] for r in sorted(qualified, key=sort_key)[:capacity]]
    return dict(
        available=len(qualified),
        loss=len(rows) - len(qualified),
        selected=ids,
        underfill=len(ids) < capacity,
    )


def _features(
    line: Corridor, site: dict, decision: datetime, weather: dict | None
) -> dict:
    aid = line.asset_id
    base = vintage(site.get("baseline", []), decision)
    details = descriptors(line, site, decision)
    exposure = (
        assignment(line, weather["gusts"], bounds=weather["bounds"])
        if weather
        else None
    )
    canopy = details["canopy"] or {}
    leaf = details["leaf"] or {}
    return dict(
        asset_id=aid,
        geometry_revision=line.revision,
        context=details,
        weather=exposure,
        baseline_version=base["version"] if base else None,
        utility_rank=base.get("utility_rank") if base else None,
        score=base.get("score") if base else None,
        wind_speed=base.get("wind_speed") if base else None,
        gust=exposure["mean"] if exposure else None,
        wetness=(details["wetness"] or {}).get("percentile"),
        canopy=canopy["cover_pct"] if canopy.get("valid_fraction", 0) >= 0.9 else None,
        season={"leaf-on": 1, "leaf-off": 0}.get(leaf.get("state", "")),
    )


def compare(lines: list[Corridor], design: dict) -> dict:
    """Freeze entire storms and region holdouts before joining optional outcomes."""
    split = instant(design["split"])
    capacity = design["capacity"]
    if type(capacity) is not int or not 1 <= capacity <= 1000:
        raise ValueError("Invalid capacity.")
    holdout = set(design.get("holdout", []))
    population = {line.asset_id: line for line in lines}
    storms: dict[str, tuple[str, str, str]] = {}
    cases = []
    for case in design["cases"]:
        t = instant(case["decision"])
        start, end = instant(case["storm_start"]), instant(case["storm_end"])
        if not t <= start < end or start < split < end:
            raise ValueError(
                "Keep entire storms on one side of the split, after the decision."
            )
        phase = "train" if end <= split else "evaluation"
        if phase == "evaluation" and t < split:
            raise ValueError("Evaluation decisions must follow the training period.")
        identity = (phase, utc(start), utc(end))
        if storms.setdefault(case["storm"], identity) != identity:
            raise ValueError("Storm crosses partitions or has inconsistent dates.")
        if phase == "train" and case["region"] in holdout:
            continue
        weather = vintage(
            [
                v
                for v in case.get("weather", [])
                if instant(v["start"]) == start and instant(v["end"]) == end
            ],
            t,
        )
        ids = [s["asset_id"] for s in case["sites"]]
        if len(set(ids)) != len(ids) or not set(ids) <= population.keys() or not ids:
            raise ValueError("Choose unique existing corridor IDs.")
        rows = [
            _features(population[s["asset_id"]], s, t, weather) for s in case["sites"]
        ]
        missing = Counter(
            k for r in rows for k in set().union(*ORDERS.values()) if r[k] is None
        )
        methods = {m: _order(rows, keys, capacity) for m, keys in ORDERS.items()}
        common = [
            r
            for r in rows
            if all(r[k] is not None for keys in ORDERS.values() for k in keys)
        ]
        for name, keys in ORDERS.items():
            methods[name]["common_selection"] = _order(common, keys, capacity)[
                "selected"
            ]
        cut = instant(case["cutoff"])
        if cut < end:
            raise ValueError("Use a common follow-up through the storm.")
        confirmed: dict[str, bool] = {}
        for event in sorted(
            case.get("visits", []), key=lambda e: instant(e["visited"])
        ):
            if (
                t <= instant(event["visited"]) < cut
                and type(event["actionable"]) is bool
                and event["asset_id"] in ids
            ):
                confirmed.setdefault(event["asset_id"], event["actionable"])
        for result in methods.values():
            selected = set(result["selected"])
            n = len(selected)
            count = sum(confirmed[i] for i in selected & confirmed.keys())
            unknown = len(selected - confirmed.keys())
            result.update(
                confirmed=count,
                unknown=unknown,
                bounds=[count / n, (count + unknown) / n] if n else None,
            )
        cases.append(
            dict(
                phase=phase,
                storm=case["storm"],
                region=case["region"],
                holdout=case["region"] in holdout,
                decision=utc(t),
                start=utc(start),
                end=utc(end),
                cutoff=utc(cut),
                weather_version=weather["version"] if weather else None,
                weather_revision=fingerprint(weather) if weather else None,
                eligible=len(ids),
                common=len(common),
                missing=dict(missing),
                methods=methods,
                rows=rows,
            )
        )
    return dict(
        split=utc(split),
        capacity=capacity,
        asset_class="overhead_distribution_line",
        geometry={
            k: dict(original=v.geometry, revision=v.revision)
            for k, v in population.items()
        },
        orders=ORDERS,
        cases=cases,
        statement="Exploratory availability and shortlist comparison only. No operational priority changes.",
    )
