"""Opt-in local NWS client. Only the workstation service constructs this worker."""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import requests

from .archive import Archive, disable, fingerprint
from .gridpoint import instant, utc, window
from .store import WorkspaceChanged, WorkspaceStore

ROOT = "https://api.weather.gov"
GRID = re.compile(
    r"https://api\.weather\.gov/gridpoints/([A-Z0-9]{3,4}/\d{1,5},\d{1,5})"
)
AGENT = "ClimaGrid/0.3.0 (https://github.com/TemidireAdesiji/climagrid)"
H = timedelta(hours=1)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def candidates(assets: list[dict]) -> dict[str, str]:
    """Only these line classes participate. Round to NWS point precision."""
    return {
        a["asset_id"]: f"{a['lat']:.4f},{a['lon']:.4f}"
        for a in assets
        if a.get("asset_type", "").lower()
        in {"distribution_line", "overhead_line", "overhead_distribution_line"}
    }


def geometry_revision(asset: dict) -> str:
    """Retain distinct local positions even when NWS rounds them to one lookup."""
    return fingerprint([float(asset["lat"]), float(asset["lon"])])


def policy(a: Archive) -> dict:
    row = a.db.execute(
        "SELECT * FROM refresh_policy WHERE workspace=?", (a.key,)
    ).fetchone()
    return dict(row) if row else {}


def current(
    a: Archive, cell: str, now: datetime, age: float | None
) -> tuple[dict, list[dict]]:
    """Separate decision, issue, first receipt and subsequent successful checks."""
    last = a.last(cell, now)
    runs = a.runs(cell, now)
    info = dict(
        cell=cell,
        success=last.get("success"),
        checked=last.get("checked"),
        error=last.get("error"),
    )
    for i, r in enumerate(runs):
        support = window(json.loads(r["intervals"]), now, now + 72 * H)
        if not support["intervals"]:
            continue
        hours = (
            (now - instant(r["issued"])).total_seconds() / 3600 if r["issued"] else None
        )
        state = (
            "unknown"
            if hours is None
            else "unconfigured"
            if age is None
            else "stale"
            if hours > age
            else "current"
        )
        if last.get("version") != r["id"] or last.get("error"):
            state = "last good"
        return {
            **info,
            **support,
            "age": hours,
            "stale": hours is not None and age is not None and hours > age,
            "state": state,
            "version": r["id"],
            "issued": r["issued"],
            "seen": r["seen"],
        }, runs[i:]
    return {**info, "state": "unavailable"}, []


def _delay(value: str, now: datetime) -> float:
    if value.isdigit():
        return float(value)
    try:
        return max(0, (instant(parsedate_to_datetime(value)) - now).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return 0


class Provider:
    """A single serial worker per trusted workstation. No catch-up queue."""

    def __init__(
        self,
        store: WorkspaceStore,
        clock: Callable[[], datetime] = now_utc,
        get: Callable = requests.get,
        sleep: Callable = time.sleep,
    ):
        self.store = store
        self.clock, self.get, self.sleep = clock, get, sleep
        self.on_refresh: Callable[[Archive, datetime], None] | None = None
        self.lock = threading.Lock()
        self.retry: datetime | None = None

    def describe(self, key: str) -> dict:
        assets = self.store.snapshot(key, "utility")["assets"]
        points = candidates(assets)
        geometry = {r["asset_id"]: geometry_revision(r) for r in assets}
        now = self.clock()
        with self.store.connect() as db:
            db.execute("BEGIN")
            a = Archive(db, key)
            p = policy(a)
            cells = set()
            failures = {}
            for asset, coords in points.items():
                m = a.mapping(asset)
                err = a.last("point/" + coords, now).get("error")
                if err:
                    failures[asset] = err
                if m and m["geometry"] == geometry[asset]:
                    cells.add(m["cell"])
            return dict(
                points=sorted(set(points.values())),
                approval=fingerprint(points),
                start=utc(now),
                end=utc(now + 72 * H),
                failures=failures,
                cells=[current(a, c, now, p.get("age"))[0] for c in sorted(cells)],
                **{k: p.get(k) for k in ("minutes", "due", "result", "age", "retry")},
            )

    def configure(
        self, key: str, approval: str | None, minutes: int | None, age: float | None
    ) -> None:
        points = candidates(self.store.snapshot(key, "utility")["assets"])
        if minutes and (not points or fingerprint(points) != approval):
            raise WorkspaceChanged
        due = utc(self.clock() + timedelta(minutes=minutes)) if minutes else None
        with self.store.connect() as db:
            db.execute(
                """INSERT INTO refresh_policy(workspace,approval,minutes,age,due)
                VALUES(?,?,?,?,?) ON CONFLICT(workspace) DO UPDATE SET approval=excluded.approval,
                minutes=excluded.minutes,age=excluded.age,due=excluded.due""",
                (key, approval if minutes else None, minutes, age, due),
            )

            if age is None:
                disable(Archive(db, key), self.clock())

    def tick(self, key: str) -> None:
        with self.store.connect() as db:
            t = utc(self.clock())
            db.execute(
                "UPDATE episode SET closed=?,state='Expired' WHERE workspace=? AND closed IS NULL AND expires<=?",
                (t, key, t),
            )
            p = policy(Archive(db, key))
        if p.get("due") and instant(p["due"]) <= self.clock():
            try:
                self.refresh(key, p["approval"], scheduled=True)
            except WorkspaceChanged:
                return

    def _fetch(
        self, path: str, prev: dict
    ) -> tuple[requests.Response | None, str | None]:
        headers = {"User-Agent": AGENT, "Accept": "application/geo+json"}
        if prev.get("version"):
            if prev.get("etag"):
                headers["If-None-Match"] = prev["etag"]
            if prev.get("modified"):
                headers["If-Modified-Since"] = prev["modified"]
        for attempt in range(3):
            if self.retry and self.clock() < self.retry:
                return None, "Rate limited"
            delay = 2**attempt
            response = None
            try:
                response = self.get(
                    ROOT + path, headers=headers, timeout=(4, 12), allow_redirects=False
                )
                status = response.status_code
                if status == 304 and not prev.get("version"):
                    return response, "Unexpected 304"
                if status in (200, 304):
                    return response, None
                error = f"HTTP {status}"
                if status != 429 and status < 500:
                    return response, error
                wait = _delay(response.headers.get("Retry-After", ""), self.clock())
                if wait > 10 or (attempt == 2 and (status == 429 or wait)):
                    try:
                        self.retry = self.clock() + timedelta(seconds=max(wait, 60))
                    except OverflowError:
                        self.retry = datetime.max.replace(tzinfo=timezone.utc)
                    return response, error
                delay = max(delay, int(wait + 0.999))
            except requests.RequestException as exc:
                error = (
                    "Timeout"
                    if isinstance(exc, requests.Timeout)
                    else "Connection failure"
                )
            if attempt < 2:
                self.sleep(delay)
        return response, error

    def refresh(self, key: str, approval: str, *, scheduled: bool = False) -> None:
        if not self.lock.acquire(blocking=False):
            raise WorkspaceChanged
        try:
            self._run(key, approval, scheduled)
        finally:
            self.lock.release()

    def _run(self, key: str, approval: str, scheduled: bool) -> None:
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT OR IGNORE INTO refresh_policy(workspace) VALUES(?)", (key,)
            )
            a = Archive(db, key)
            p = policy(a)
            t = self.clock()
            if scheduled:
                if (
                    not p.get("due")
                    or instant(p["due"]) > t
                    or p["approval"] != approval
                ):
                    return
                # Reserve the next slot before any network activity, also across restart.
                db.execute(
                    "UPDATE refresh_policy SET due=?,result='Scheduled check started' WHERE workspace=?",
                    (utc(t + timedelta(minutes=p["minutes"])), key),
                )
            self.retry = instant(p["retry"]) if p.get("retry") else None
        try:
            assets = self.store.snapshot(key, "utility")["assets"]
            geometry = {r["asset_id"]: geometry_revision(r) for r in assets}
            points = candidates(assets)
            if not points or fingerprint(points) != approval:
                raise WorkspaceChanged
        except WorkspaceChanged:
            with self.store.connect() as db:
                db.execute(
                    "UPDATE refresh_policy SET result='Workspace changed. Check locations.' WHERE workspace=?",
                    (key,),
                )
            raise
        assigned: dict[str, str] = {}
        lookups: dict[str, list[str]] = {}
        with self.store.connect() as db:
            a = Archive(db, key)
            for asset, coords in points.items():
                m = a.mapping(asset)
                if (
                    m
                    and m["geometry"] == geometry[asset]
                    and t - instant(m["checked"]) < 7 * 24 * H
                ):
                    assigned[asset] = m["cell"]
                else:
                    lookups.setdefault(coords, []).append(asset)
        failed = 0
        for coords, ids in lookups.items():
            res, error = self._fetch("/points/" + coords, {})
            stamp = self.clock()
            cell = None
            if res is not None and not error:
                try:
                    link = res.json()["properties"]["forecastGridData"]
                    match = GRID.fullmatch(link)
                    if not match:
                        raise ValueError
                    cell = match.group(1)
                except (ValueError, KeyError, TypeError):
                    error = "Invalid NWS grid link"
            with self.store.connect() as db:
                a = Archive(db, key)
                if cell:
                    for asset in ids:
                        a.locate(asset, geometry[asset], cell, stamp)
                        assigned[asset] = cell
                else:
                    failed += 1
                a.record(
                    "point/" + coords,
                    stamp,
                    res.status_code if res is not None else None,
                    error=error,
                )
        cells = sorted(set(assigned.values()))
        for cell in cells:
            with self.store.connect() as db:
                prev = Archive(db, key).last(cell, self.clock())
            res, error = self._fetch("/gridpoints/" + cell, prev)
            stamp = self.clock()
            status = res.status_code if res is not None else None
            with self.store.connect() as db:
                a = Archive(db, key)
                try:
                    v = (
                        a.remember(cell, res.json(), stamp)
                        if res is not None and status == 200
                        else None
                    )
                    headers = res.headers if res is not None else {}
                    a.record(
                        cell,
                        stamp,
                        status,
                        v,
                        error,
                        headers.get("ETag"),
                        headers.get("Last-Modified"),
                    )
                except (
                    ValueError,
                    KeyError,
                    TypeError,
                    AttributeError,
                    OverflowError,
                ) as exc:
                    error = (
                        str(exc)
                        if str(exc).startswith("Unsupported wind")
                        else "Invalid NWS grid"
                    )
                    a.record(cell, stamp, status, error=error)
                failed += int(bool(error))
                a.prune(cell)
        with self.store.connect() as db:
            db.execute(
                "UPDATE refresh_policy SET retry=?, result=? WHERE workspace=?",
                (
                    utc(self.retry)
                    if self.retry and self.retry > self.clock()
                    else None,
                    f"{len(cells)} cells checked · {failed} failures",
                    key,
                ),
            )
            if (
                self.on_refresh
                and db.execute(
                    "SELECT 1 FROM workspace WHERE key=? AND mode='utility'", (key,)
                ).fetchone()
            ):
                self.on_refresh(Archive(db, key), self.clock())
