"""Bounded SQLite storage, scoped to a random browser credential."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from .analytics import POLICY, analyze_assets
from .archive import SCHEMA
from .demo import DEMO_INSPECTIONS, demo_snapshot
from .imports import MAX_ASSETS, MAX_OBSERVATIONS, ImportProblem
from .reports import _cell


class DemoFull(Exception):
    pass


class WorkspaceChanged(Exception):
    """Another tab changed the workspace while this request was in progress."""


@lru_cache(maxsize=1)
def cached_demo() -> dict:
    return demo_snapshot()


@lru_cache(maxsize=1)
def _empty() -> dict:
    return analyze_assets([], [])


def _dump(value: object) -> str:
    return json.dumps(value, separators=(",", ":"), allow_nan=False)


class WorkspaceStore:
    def __init__(self, directory: Path, *, public: bool = False):
        self.public = public
        directory.mkdir(exist_ok=True, parents=True, mode=0o700)
        self.path = directory / "operations.sqlite3"
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(
                """
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS expiry (key TEXT PRIMARY KEY, deadline INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS workspace (
                    key TEXT PRIMARY KEY, mode TEXT NOT NULL DEFAULT 'demo',
                    revision INTEGER NOT NULL DEFAULT 0,
                    assets TEXT NOT NULL DEFAULT '[]', observations TEXT NOT NULL DEFAULT '[]',
                    analysis TEXT, scenario TEXT NOT NULL DEFAULT '[]'
                );
                CREATE TABLE IF NOT EXISTS inspection (
                    workspace_key TEXT NOT NULL, mode TEXT NOT NULL, asset_id TEXT NOT NULL,
                    status TEXT NOT NULL, note TEXT NOT NULL, updated_at TEXT NOT NULL, planned_date TEXT,
                    PRIMARY KEY (workspace_key, mode, asset_id)
                );
                CREATE TABLE IF NOT EXISTS inspection_event (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, workspace_key TEXT NOT NULL, mode TEXT NOT NULL,
                    asset_id TEXT NOT NULL, status TEXT NOT NULL, note TEXT NOT NULL,
                    planned_date TEXT, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS event_lookup ON inspection_event(workspace_key, mode, asset_id, id);
            """
                + SCHEMA
                + "COMMIT;"
            )
        self.path.chmod(0o600)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA foreign_keys=ON")
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _delete(db: sqlite3.Connection, key: str) -> None:
        db.execute("DELETE FROM inspection_event WHERE workspace_key=?", (key,))
        db.execute("DELETE FROM inspection WHERE workspace_key=?", (key,))
        db.execute("DELETE FROM workspace WHERE key=?", (key,))
        db.execute("DELETE FROM expiry WHERE key=?", (key,))

    def expire(self):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for row in db.execute(
                "SELECT key FROM expiry WHERE deadline<=unixepoch()"
            ).fetchall():
                self._delete(db, row[0])

    def reset(self, key: str):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM workspace WHERE key=?", (key,)).fetchone():
                raise WorkspaceChanged
            revision = db.execute(
                "SELECT revision FROM workspace WHERE key=?", (key,)
            ).fetchone()[0]
            db.execute("DELETE FROM inspection_event WHERE workspace_key=?", (key,))
            db.execute("DELETE FROM inspection WHERE workspace_key=?", (key,))
            db.execute("DELETE FROM workspace WHERE key=?", (key,))
            db.execute(
                "INSERT INTO workspace(key,revision) VALUES(?,?)", (key, revision + 1)
            )
            self._seed_demo(db, key)

    def session(self, cookie: str | None) -> tuple[str, str | None]:
        with self.connect() as db:
            if self.public:
                db.execute("BEGIN IMMEDIATE")
            if cookie and len(cookie) <= 128:
                key = hashlib.sha256(cookie.encode()).hexdigest()
                query = (
                    "SELECT 1 FROM expiry WHERE key=? AND deadline>unixepoch()"
                    if self.public
                    else "SELECT 1 FROM workspace WHERE key=?"
                )
                if db.execute(query, (key,)).fetchone():
                    return key, None
            if (
                self.public
                and db.execute("SELECT COUNT(*) FROM expiry").fetchone()[0] >= 100
            ):
                raise DemoFull
            token = secrets.token_urlsafe(32)
            key = hashlib.sha256(token.encode()).hexdigest()
            db.execute("INSERT INTO workspace(key) VALUES (?)", (key,))
            if self.public:
                db.execute("INSERT INTO expiry VALUES(?,unixepoch()+3600)", (key,))
            self._seed_demo(db, key)
            return key, token

    @staticmethod
    def _seed_demo(db: sqlite3.Connection, key: str) -> None:
        for asset_id, status, planned, stamp, note in DEMO_INSPECTIONS:
            values = (key, "demo", asset_id, status, note, stamp, planned)
            db.execute("INSERT INTO inspection VALUES(?,?,?,?,?,?,?)", values)
            db.execute(
                "INSERT INTO inspection_event(workspace_key,mode,asset_id,status,note,updated_at,planned_date) "
                "VALUES(?,?,?,?,?,?,?)",
                values,
            )

    def local_session(self) -> str:
        # This mode is explicit and only served on the trusted workstation's
        # loopback interface. Its stable key survives profile and device backups.
        key = "local-workstation"
        with self.connect() as db:
            inserted = db.execute(
                "INSERT OR IGNORE INTO workspace(key) VALUES (?)", (key,)
            ).rowcount
            if inserted:
                self._seed_demo(db, key)
        return key

    def select(self, key: str, mode: str):
        with self.connect() as db:
            db.execute(
                "UPDATE workspace SET mode=?, revision=revision+1 WHERE key=?",
                (mode, key),
            )

    def snapshot(self, key: str, expected_mode: str | None = None) -> dict:
        with self.connect() as db:
            db.execute("BEGIN")
            row = db.execute(
                "SELECT mode, analysis, revision FROM workspace WHERE key=?", (key,)
            ).fetchone()
            if row is None:
                raise WorkspaceChanged
            mode = row["mode"]
            if expected_mode and mode != expected_mode:
                raise WorkspaceChanged
            inspections = {
                entry["asset_id"]: dict(entry)
                for entry in db.execute(
                    "SELECT asset_id,status,note,planned_date,updated_at AS inspection_updated_at FROM inspection "
                    "WHERE workspace_key=? AND mode=?",
                    (key, mode),
                )
            }
            events: dict[str, list] = {}
            for event in db.execute(
                "SELECT asset_id,status,note,updated_at,planned_date FROM ("
                "SELECT *,ROW_NUMBER() OVER (PARTITION BY asset_id ORDER BY id DESC) AS n "
                "FROM inspection_event WHERE workspace_key=? AND mode=?) WHERE n<=5 ORDER BY id DESC",
                (key, mode),
            ):
                events.setdefault(event["asset_id"], []).append(dict(event))
        if mode == "demo":
            analysis = cached_demo()
        else:
            analysis = json.loads(row["analysis"]) if row["analysis"] else _empty()
            if analysis.get("policy") != POLICY or any(
                "peak_inputs" not in asset for asset in analysis["assets"]
            ):
                # Rebuild pre-policy snapshots from stored inputs, preserving decisions.
                with self.connect() as db:
                    saved = db.execute(
                        "SELECT * FROM workspace WHERE key=? AND revision=?",
                        (key, row["revision"]),
                    ).fetchone()
                    if saved is None:
                        raise WorkspaceChanged
                    scenario = json.loads(saved["scenario"])
                    analysis = analyze_assets(
                        json.loads(saved["assets"]),
                        json.loads(saved["observations"]),
                        forecast_observations=scenario or None,
                    )
                    if scenario:
                        analysis["forecast_method"] = "Imported weather forecast"
                    if not db.execute(
                        "UPDATE workspace SET analysis=? WHERE key=? AND revision=?",
                        (_dump(analysis), key, row["revision"]),
                    ).rowcount:
                        raise WorkspaceChanged
        assets = [
            {
                **asset,
                "status": "open",
                "note": "",
                "inspection_updated_at": None,
                "planned_date": None,
                "events": events.get(asset["asset_id"], []),
                **inspections.get(asset["asset_id"], {}),
            }
            for asset in analysis["assets"]
        ]
        return {
            **analysis,
            "mode": mode,
            "name": analysis.get("name")
            or (
                "Cascade Electric Cooperative"
                if mode == "demo"
                else "Utility workspace"
            ),
            "area": analysis.get("area")
            or ("Central Washington" if mode == "demo" else "Imported territory"),
            "assets": assets,
        }

    def record_inspection(
        self,
        key: str,
        asset_id: str,
        status: str,
        note: str,
        mode: str,
        planned_date: str | None,
        previous_update: str | None,
    ):
        snapshot = self.snapshot(key, mode)
        if asset_id not in {asset["asset_id"] for asset in snapshot["assets"]}:
            raise KeyError(asset_id)
        updated = datetime.now(timezone.utc).isoformat()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if (
                db.execute("SELECT mode FROM workspace WHERE key=?", (key,)).fetchone()[
                    0
                ]
                != mode
            ):
                raise WorkspaceChanged
            current = db.execute(
                "SELECT updated_at FROM inspection WHERE workspace_key=? AND mode=? AND asset_id=?",
                (key, mode, asset_id),
            ).fetchone()
            if (current[0] if current else None) != previous_update:
                raise WorkspaceChanged
            values = (key, mode, asset_id, status, note, updated, planned_date)
            db.execute(
                "INSERT INTO inspection(workspace_key,mode,asset_id,status,note,updated_at,planned_date) "
                "VALUES (?,?,?,?,?,?,?) ON CONFLICT(workspace_key,mode,asset_id) DO UPDATE SET "
                "status=excluded.status, note=excluded.note, planned_date=excluded.planned_date, updated_at=excluded.updated_at",
                values,
            )
            db.execute(
                "INSERT INTO inspection_event(workspace_key,mode,asset_id,status,note,updated_at,planned_date) "
                "VALUES (?,?,?,?,?,?,?)",
                values,
            )

    def forecast_template(self, key: str) -> str:
        snapshot = self.snapshot(key)
        day = (
            date.fromisoformat(snapshot["as_of"][:10])
            if snapshot["as_of"]
            else date.today()
        )
        day += timedelta(days=1)
        identifier = (
            snapshot["assets"][0]["asset_id"]
            if snapshot["mode"] == "utility" and snapshot["assets"]
            else "EX-001"
        )
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(
            (
                "asset_id",
                "timestamp",
                "temperature_c",
                "wind_m_s",
                "solar_w_m2",
                "precip_mm_h",
                "soil_moisture_pct",
            )
        )
        # Headers and a blank measurement row prompt operators to supply their
        # own forecast values, avoiding accidental import of invented weather.
        writer.writerow((_cell(identifier), f"{day}T00:00:00Z", "", "", "", "", ""))
        return output.getvalue()

    def import_records(
        self,
        key: str,
        rows: list[dict],
        *,
        kind: str,
        source: str = "Weather CSV",
        expected_location: tuple[str, float, float] | None = None,
    ):
        with self.connect() as db:
            current = db.execute(
                "SELECT * FROM workspace WHERE key=?", (key,)
            ).fetchone()
        if current is None:
            raise WorkspaceChanged
        assets = {a["asset_id"]: a for a in json.loads(current["assets"])}
        observations = {
            (r["asset_id"], r["timestamp"]): r
            for r in json.loads(current["observations"])
        }
        scenario = json.loads(current["scenario"])
        observed_ids = {asset_id for asset_id, _ in observations} | {
            r["asset_id"] for r in scenario
        }
        if expected_location:
            asset_id, lat, lon = expected_location
            asset = assets.get(asset_id)
            if (
                current["mode"] != "utility"
                or not asset
                or (lat, lon) != (asset["lat"], asset["lon"])
            ):
                raise WorkspaceChanged
        for record in rows:
            asset_id = record["asset_id"]
            if kind == "assets":
                old = assets.get(asset_id, {})
                if asset_id in observed_ids and (old["lat"], old["lon"]) != (
                    record["lat"],
                    record["lon"],
                ):
                    raise ImportProblem(
                        f"'{asset_id}' has weather observations at its existing coordinates. Use a new asset ID for a different location."
                    )
                assets[asset_id] = {**old, **record}
                continue
            if asset_id not in assets:
                raise ImportProblem(
                    f"Unknown asset_id '{asset_id}'. Import its equipment record first."
                )
            if kind == "weather":
                idx = (asset_id, record["timestamp"])
                old = observations.get(idx, {})
                merged = {**old, "asset_id": asset_id, "timestamp": idx[1]}
                origins = dict(old.get("origins", {}))
                for field in record.keys() - {"asset_id", "timestamp"}:
                    if source == "NASA POWER" and origins.get(field) == "Weather CSV":
                        continue
                    merged[field] = record[field]
                    origins[field] = source
                observations[idx] = {**merged, "origins": origins}
        if kind == "forecast":
            scenario = rows
        if (
            len(assets) > MAX_ASSETS
            or len(observations) > MAX_OBSERVATIONS
            or len(scenario) > MAX_OBSERVATIONS
        ):
            raise ImportProblem(
                f"A workspace supports {MAX_ASSETS:,} assets and {MAX_OBSERVATIONS:,} hourly records per weather dataset."
            )
        if self.public and (
            len(assets) > 100 or max(len(observations), len(scenario)) > 5000
        ):
            raise ImportProblem(
                "Public demo limit reached. Use up to 100 sites and 5,000 rows per weather dataset."
            )
        asset_rows = list(assets.values())
        weather_rows = list(observations.values())
        if scenario and kind == "weather":
            latest_day = max(row["timestamp"][:10] for row in weather_rows)
            # A new observation window supersedes any previously issued outlook.
            old_analysis = json.loads(current["analysis"] or "{}")
            if latest_day != (old_analysis.get("as_of") or "")[:10]:
                scenario = []
        try:
            analysis = analyze_assets(
                asset_rows, weather_rows, forecast_observations=scenario or None
            )
        except ValueError as exc:
            raise ImportProblem(str(exc)) from exc
        if scenario:
            analysis["forecast_method"] = "Imported weather forecast"
        values = (
            _dump(asset_rows),
            _dump(weather_rows),
            _dump(scenario),
            _dump(analysis),
            key,
            current["revision"],
        )
        with self.connect() as db:
            updated = db.execute(
                "UPDATE workspace SET assets=?, observations=?, scenario=?, analysis=?, mode='utility', "
                "revision=revision+1 WHERE key=? AND revision=?",
                values,
            ).rowcount
            if not updated:
                raise WorkspaceChanged
