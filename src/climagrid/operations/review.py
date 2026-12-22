"""Freeze a local, point-in-time gust screen and cell-level watch evidence."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field

from .archive import Archive, encode, fingerprint
from .findings import Design
from .gridpoint import instant, utc, window
from .imports import ImportProblem
from .provider import H, candidates, current, geometry_revision, policy
from .store import WorkspaceChanged


class Plan(BaseModel):
    """Elapsed hours from the decision. Optional whole-hour start for custom windows."""

    design: Design = Field(default_factory=lambda: Design.model_validate({}))
    zone: str = "UTC"
    offset: int = Field(0, ge=0, lt=72)
    hours: int = Field(72, ge=1, le=72)
    capacity: int = Field(5, ge=1, le=1000)
    align: bool = False
    area: str = ""
    threshold: float | None = Field(None, ge=0, allow_inf_nan=False)
    operator: Literal[">=", ">"] = ">="
    overrides: dict[str, str] = Field(default_factory=dict, max_length=1000)


def _evidence(
    a: Archive,
    cell: str,
    now: datetime,
    start: datetime,
    end: datetime,
    age: float | None,
) -> dict:
    info, runs = current(a, cell, now, age)
    support = window(json.loads(runs[0]["intervals"]) if runs else [], start, end)
    data = {
        **info,
        **support,
        "prior": None,
        "change": None,
        "previous": None,
        "reason": "No previous run",
    }
    if not support["complete"]:
        data["reason"] = "Incomplete current window"
    if len(runs) > 1:
        prior = runs[1]
        data["previous"] = prior["id"]
        old = window(json.loads(prior["intervals"]), start, end)
        if not old["complete"]:
            data["reason"] = "Incomplete previous window"
        elif support["complete"]:
            data.update(
                prior=old["peak"], change=support["peak"] - old["peak"], reason=None
            )
    return data


def _watch(
    a: Archive,
    rows: list[dict],
    rule: dict,
    revision: str,
    now: datetime,
    end: datetime,
) -> list[dict]:
    events = []
    t = utc(now)
    a.db.execute(
        """UPDATE episode SET closed=?,state='Expired' WHERE workspace=? AND closed IS NULL AND (expires<=? OR revision!=?)""",
        (t, a.key, t, revision),
    )
    groups: dict[str, list[dict]] = {}
    for row in rows:
        if row["cell"]:
            groups.setdefault(row["cell"], []).append(row)
    for old_cell in a.db.execute(
        "SELECT id, cell, affected FROM episode WHERE workspace=? AND closed IS NULL",
        (a.key,),
    ).fetchall():
        if old_cell["cell"] not in groups:
            a.db.execute(
                "UPDATE episode SET state='Unknown', updated=? WHERE id=?",
                (t, old_cell["id"]),
            )
            events.append(
                dict(
                    cell=old_cell["cell"],
                    ids=json.loads(old_cell["affected"]),
                    state="Unknown",
                    episode=old_cell["id"],
                    new=False,
                )
            )
    for cell, group in groups.items():
        ids = sorted(r["asset_id"] for r in group)
        old = a.db.execute(
            "SELECT id FROM episode WHERE workspace=? AND cell=? AND revision=? AND closed IS NULL",
            (a.key, cell, revision),
        ).fetchone()
        first = group[0]
        conclusive = all(r["complete"] and r["state"] == "current" for r in group)
        above = conclusive and (
            first["peak"] >= rule["threshold"]
            if rule["operator"] == ">="
            else first["peak"] > rule["threshold"]
        )
        state = (
            "Unknown" if not conclusive else "Active" if above else "Below threshold"
        )
        episode = old[0] if old else None
        if old:
            close = conclusive and not above
            a.db.execute(
                "UPDATE episode SET updated=?,state=?,closed=?,affected=?,expires=? WHERE id=?",
                (
                    t,
                    state,
                    t if close else None,
                    encode(ids),
                    utc(end)
                    if conclusive
                    else a.db.execute(
                        "SELECT expires FROM episode WHERE id=?", (episode,)
                    ).fetchone()[0],
                    episode,
                ),
            )
        elif above:
            episode = a.db.execute(
                """INSERT INTO episode(workspace,cell,revision,opened,updated,state,affected,expires)
                        VALUES(?,?,?,?,?,?,?,?)""",
                (a.key, cell, revision, t, t, state, encode(ids), utc(end)),
            ).lastrowid
        events.append(
            dict(
                cell=cell,
                ids=ids,
                state=state,
                episode=episode,
                new=bool(above and not old),
            )
        )
    return events


def freeze(a: Archive, now: datetime, plan: Plan, *, automatic: bool = False) -> dict:
    """Snapshot the register, paired sources, shortlist and rule in one write transaction."""
    try:
        ZoneInfo(plan.zone)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise ImportProblem("Use an IANA time zone such as America/New_York.") from exc
    now = instant(now)
    start = now + plan.offset * H
    if plan.align and (start.minute or start.second or start.microsecond):
        start = start.replace(minute=0, second=0, microsecond=0) + H
    end = start + plan.hours * H
    if end > now + 72 * H or (
        plan.align and plan.threshold is not None and plan.offset + plan.hours >= 72
    ):
        raise ImportProblem("End the interval within 72 hours.")
    saved = a.db.execute(
        "SELECT assets FROM workspace WHERE key=? AND mode='utility'", (a.key,)
    ).fetchone()
    if not saved:
        raise WorkspaceChanged
    assets = json.loads(saved[0])
    points = candidates(assets)
    age = policy(a).get("age")
    rows = []
    excluded = {}
    mappings = {}
    versions: list[int] = []
    cells: dict[str, dict] = {}
    for asset in assets:
        aid = asset["asset_id"]
        if aid not in points or (plan.area and asset.get("area") != plan.area):
            excluded[aid] = "Outside line class or area"
            continue
        m = a.mapping(aid)
        if (
            not m
            or m["geometry"] != geometry_revision(asset)
            or m["checked"] > utc(now)
        ):
            item = dict(
                cell=None,
                state="unavailable",
                reason="No mapping",
                change=None,
                prior=None,
                previous=None,
                **window([], start, end),
            )
        else:
            cell = m["cell"]
            mappings[aid] = m["id"]
            if cell not in cells:
                cells[cell] = _evidence(a, cell, now, start, end, age)
                versions.extend(
                    v
                    for v in (cells[cell].get("version"), cells[cell]["previous"])
                    if v
                )
            item = cells[cell].copy()
            if (
                a.last("point/" + points[aid], now).get("error")
                or now - instant(m["checked"]) > 168 * H
            ):
                item.update(
                    state="mapping unverified",
                    prior=None,
                    change=None,
                    reason="Mapping unverified",
                )
            previous = a.db.execute(
                "SELECT cell,geometry FROM mapping WHERE workspace=? AND asset=? AND id<? ORDER BY id DESC LIMIT 1",
                (a.key, aid, m["id"]),
            ).fetchone()
            if previous and item["previous"]:
                seen = a.db.execute(
                    "SELECT seen FROM grid_version WHERE id=? AND workspace=?",
                    (item["previous"], a.key),
                ).fetchone()[0]
                if seen < m["created"]:
                    item.update(prior=None, change=None, reason="Cell remapped")
        rows.append(
            {
                **item,
                **{k: asset.get(k) for k in ("asset_id", "name", "area", "lat", "lon")},
            }
        )
    rows.sort(
        key=lambda r: (
            not r["complete"],
            -(r["peak"] if r["peak"] is not None else -1),
            r["asset_id"],
        )
    )
    ranked = [
        r for r in rows if r["complete"] and r["state"] in {"current", "unconfigured"}
    ]
    k = plan.capacity
    default = [r["asset_id"] for r in ranked[:k]]
    ties = []
    if len(ranked) > k and ranked[k - 1]["peak"] == ranked[k]["peak"]:
        ties = [r["asset_id"] for r in ranked if r["peak"] == ranked[k]["peak"]]
    eligible = [r["asset_id"] for r in rows]
    if (
        any(
            i not in eligible or not reason.strip() or len(reason) > 500
            for i, reason in plan.overrides.items()
        )
        or len(plan.overrides) > k
    ):
        raise ImportProblem(
            "Each override needs an eligible ID, space and a short reason."
        )
    selected = list(plan.overrides) + [i for i in default if i not in plan.overrides]
    events = []
    rule = None
    revision = "gust/1"
    if plan.threshold is not None:
        if age is None:
            raise ImportProblem("Configure a maximum source age first.")
        config = plan.model_dump(exclude={"overrides", "design"})
        rule = dict(metric="windGust", unit="m/s", age=age, **config)
        revision = fingerprint(rule)
        a.db.execute(
            "INSERT OR REPLACE INTO watch_rule VALUES(?,?,?)",
            (a.key, revision, encode(config)),
        )
        events = _watch(a, rows, rule, revision, now, end)
        for r in rows:
            if not r["cell"]:
                events.append(
                    dict(
                        cell=None,
                        ids=[r["asset_id"]],
                        state="Unknown",
                        episode=None,
                        new=False,
                    )
                )
    return a.freeze(
        now,
        plan.zone,
        start,
        end,
        mappings,
        versions,
        eligible,
        excluded,
        revision,
        design=plan.design.lock(now, eligible, k),
        provider="NWS",
        unit="m/s",
        rows=rows,
        capacity=k,
        ties=ties,
        tie_policy="Peak descending, then text ID",
        selected=selected[:k],
        baseline=default,
        overrides=plan.overrides,
        events=events,
        rule=rule,
        automatic=automatic,
        age_limit=age,
        area=plan.area,
        cell_count=len(cells),
        hours=plan.hours,
    )


def automatic_watch(a: Archive, now: datetime) -> None:
    row = a.db.execute(
        "SELECT config FROM watch_rule WHERE workspace=?", (a.key,)
    ).fetchone()
    if row and policy(a).get("age") is not None:
        freeze(a, now, Plan.model_validate_json(row[0]), automatic=True)
