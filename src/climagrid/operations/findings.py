"""Predeclared verification lists, append-only field evidence and paired comparisons."""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from typing import Literal
from uuid import uuid4

import numpy as np
from pydantic import BaseModel, Field

from .archive import Archive, encode
from .gridpoint import instant, utc
from .imports import ImportProblem

RUBRIC = "actionability/1"


class Design(BaseModel):
    """A census by default. Optional independent Bernoulli verification sample."""

    utility: list[str] = Field(default_factory=list, max_length=1000)
    followup_hours: int = Field(168, ge=1, le=8760)
    probabilities: dict[str, float] = Field(default_factory=dict)
    sampled: list[str] = Field(default_factory=list)
    feeders: dict[str, str] = Field(default_factory=dict)

    def lock(self, now: datetime, eligible: list[str], k: int) -> dict:
        universe = set(eligible)
        for ids in [self.utility, self.sampled]:
            if len(set(ids)) != len(ids) or not set(ids) <= universe:
                raise ImportProblem("Expected unique eligible text IDs.")
        if len(self.utility) > k:
            raise ImportProblem("Utility list exceeds capacity.")
        if self.feeders and (
            set(self.feeders) != universe or not all(self.feeders.values())
        ):
            raise ImportProblem("Assign a feeder to every eligible line.")
        p = self.probabilities
        if (p or self.sampled) and (
            set(p) != universe
            or any(not 0 < v <= 1 for v in p.values())
            or any(i not in self.sampled for i, v in p.items() if v == 1)
        ):
            raise ImportProblem(
                "Set a probability in (0, 1] for each eligible line and include all certainty units."
            )
        return dict(
            **self.model_dump(),
            rubric=RUBRIC,
            start=utc(now),
            cutoff=utc(now + timedelta(hours=self.followup_hours)),
            method="Independent Bernoulli" if p else "Full lists",
            rule="First conclusive visit per ID",
        )


class Visit(BaseModel):
    """Verification is independent of inspection status."""

    asset_id: str
    visited: datetime
    status: Literal[
        "actionable", "no_action", "inconclusive", "inaccessible", "skipped", "pending"
    ]
    category: str = Field(min_length=1, max_length=100)
    source: str = Field(min_length=1, max_length=120)
    minutes: int = Field(ge=0, le=1440)
    supersedes: str | None = None
    note: str = Field("", max_length=2000)


def append(a: Archive, doc: dict, visit: Visit, now: datetime) -> str:
    """Supersede only the latest version of a visit on the same line and review."""
    if (
        visit.asset_id not in doc["eligible"]
        or not visit.source.strip()
        or not visit.category.strip()
    ):
        raise ImportProblem("Check line, category and source.")
    if visit.visited.utcoffset() is None or instant(visit.visited) > now:
        raise ImportProblem("Supply a visit time with offset, no later than now.")
    if (
        visit.supersedes is not None
        and not a.db.execute(
            """SELECT 1 FROM visit WHERE id=? AND workspace=? AND review_id=?
        AND asset=? AND NOT EXISTS(SELECT 1 FROM visit WHERE supersedes=?)""",
            (visit.supersedes, a.key, doc["id"], visit.asset_id, visit.supersedes),
        ).fetchone()
    ):
        raise ImportProblem("Correction target is unavailable or already corrected.")
    uid = uuid4().hex
    action = {"actionable": True, "no_action": False}.get(visit.status)
    event = dict(
        visit.model_dump(),
        id=uid,
        review_id=doc["id"],
        visited=utc(visit.visited),
        recorded=utc(now),
        rubric=RUBRIC,
        actionable=action,
    )
    a.db.execute(
        "INSERT INTO visit VALUES(?,?,?,?,?,?,?,?)",
        (
            uid,
            a.key,
            doc["id"],
            visit.asset_id,
            event["visited"],
            event["recorded"],
            visit.supersedes,
            encode(event),
        ),
    )
    return uid


def _paired(
    feeder: dict[str, str], left: set[str], right: set[str], values: dict[str, bool]
) -> list[float] | None:
    """Resample whole paired feeders using the same draws for both lists."""
    union = left | right
    if not feeder or not union <= values.keys() or not left or not right:
        return None
    groups = sorted({feeder[i] for i in union})
    if (
        len(groups) < 10
        or min(len({feeder[i] for i in ids}) for ids in (left, right)) < 5
    ):
        return None
    counts = np.array(
        [
            [
                sum(values[i] for i in ids if feeder[i] == g),
                sum(feeder[i] == g for i in ids),
            ]
            for g in groups
            for ids in (left, right)
        ]
    ).reshape(-1, 2, 2)
    draws = np.random.default_rng(72).integers(len(groups), size=(2000, len(groups)))
    sums = counts[draws].sum(axis=1)
    valid = sums[(sums[:, :, 1] > 0).all(axis=1)]
    rates = valid[:, :, 0] / valid[:, :, 1]
    return list(np.quantile(rates[:, 1] - rates[:, 0], [0.025, 0.975]).tolist())


def evaluate(a: Archive, doc: dict, as_of: datetime) -> dict:
    """Reconstruct the evidence known by as_of, retaining all correction history."""
    design = doc["design"]
    events = [
        json.loads(r[0])
        for r in a.db.execute(
            """SELECT document FROM visit WHERE workspace=? AND review_id=? AND recorded<=?
          ORDER BY visited,recorded,rowid""",
            (a.key, doc["id"], utc(as_of)),
        )
    ]
    replaced = {e["supersedes"] for e in events}
    active = [
        e
        for e in events
        if e["id"] not in replaced
        and design["start"] <= e["visited"] < design["cutoff"]
    ]
    values: dict[str, bool] = {}
    for e in active:
        if e["actionable"] is not None:
            values.setdefault(e["asset_id"], e["actionable"])
    p = design["probabilities"]
    sample = set(design["sampled"])
    response = bool(sample) and sample <= values.keys()

    def metrics(ids: set[str]) -> dict:
        n = len(ids)
        checked = ids & values.keys()
        f = sum(values[i] for i in checked)
        u = n - len(checked)
        visits = [v for v in active if v["asset_id"] in ids]
        result: dict = dict(
            selected=n,
            verified=n - u,
            unknown=u,
            confirmed=f,
            underfill=n < doc["capacity"],
            bounds=[f / n, (f + u) / n] if n else None,
            visits=len(visits),
            minutes=sum(v["minutes"] for v in visits),
            repeats=len(visits) - len({v["asset_id"] for v in visits}),
        )
        if n and p and response and sample & ids:
            positives = [i for i in sample & ids if values[i]]
            result["estimate"] = sum(1 / p[i] for i in positives) / n
            result["standard_error"] = (
                math.sqrt(sum((1 - p[i]) / p[i] ** 2 for i in positives)) / n
            )
        return result

    utility_ids, review_ids = set(design["utility"]), set(doc["selected"])
    left, right = metrics(utility_ids), metrics(review_ids)
    union = utility_ids | review_ids
    outside = {e["asset_id"] for e in active} - union
    difference = None
    if utility_ids and review_ids and not left["unknown"] and not right["unknown"]:
        difference = right["bounds"][0] - left["bounds"][0]
    return dict(
        eligible=len(doc["eligible"]),
        scored=sum(row["complete"] for row in doc["rows"]),
        excluded=len(doc["excluded"]),
        overrides=len(doc["overrides"]),
        utility=left,
        climagrid=right,
        union=metrics(union),
        overlap=len(utility_ids & review_ids),
        outside=metrics(outside),
        difference=difference,
        paired_interval=_paired(design["feeders"], utility_ids, review_ids, values)
        if not p
        else None,
        design=design,
        missing_response=sorted(sample - values.keys()),
        events=events,
    )
