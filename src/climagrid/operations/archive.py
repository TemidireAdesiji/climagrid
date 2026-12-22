"""Workspace-scoped forecast archive. Callers own the transaction."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from .gridpoint import PARSER, parse, utc

SCHEMA = """
CREATE TABLE IF NOT EXISTS visit (id TEXT PRIMARY KEY, workspace TEXT REFERENCES workspace(key) ON DELETE CASCADE, review_id TEXT REFERENCES review(id) ON DELETE CASCADE, asset TEXT, visited TEXT, recorded TEXT, supersedes TEXT UNIQUE REFERENCES visit(id), document TEXT);
CREATE INDEX IF NOT EXISTS visits_for_review ON visit(workspace,review_id,visited);
CREATE TABLE IF NOT EXISTS watch_rule (workspace TEXT PRIMARY KEY REFERENCES workspace(key) ON DELETE CASCADE, revision TEXT, config TEXT);
CREATE TABLE IF NOT EXISTS episode (id INTEGER PRIMARY KEY, workspace TEXT REFERENCES workspace(key) ON DELETE CASCADE, cell TEXT, revision TEXT, opened TEXT, updated TEXT, state TEXT, closed TEXT, affected TEXT, expires TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS open_episode ON episode(workspace,cell,revision) WHERE closed IS NULL;
CREATE TABLE IF NOT EXISTS refresh_policy (workspace TEXT PRIMARY KEY REFERENCES workspace(key) ON DELETE CASCADE, approval TEXT, minutes INTEGER, age REAL, due TEXT, result TEXT, retry TEXT);
CREATE TABLE IF NOT EXISTS mapping (
 id INTEGER PRIMARY KEY, workspace TEXT REFERENCES workspace(key) ON DELETE CASCADE,
 asset TEXT NOT NULL, geometry TEXT NOT NULL, provider TEXT DEFAULT 'NWS',
 cell TEXT NOT NULL, checked TEXT NOT NULL, created TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS mapping_lookup ON mapping(workspace,asset,id);
CREATE TABLE IF NOT EXISTS grid_version (
 id INTEGER PRIMARY KEY, workspace TEXT REFERENCES workspace(key) ON DELETE CASCADE,
 provider TEXT DEFAULT 'NWS', cell TEXT NOT NULL, issued TEXT, seen TEXT NOT NULL,
 fingerprint TEXT NOT NULL, parser TEXT NOT NULL, payload TEXT NOT NULL, intervals TEXT NOT NULL,
 UNIQUE(workspace,provider,cell,fingerprint,parser));
CREATE INDEX IF NOT EXISTS version_lookup ON grid_version(workspace,cell,seen);
CREATE TABLE IF NOT EXISTS attempt (
 id INTEGER PRIMARY KEY, workspace TEXT REFERENCES workspace(key) ON DELETE CASCADE,
 target TEXT NOT NULL, checked TEXT NOT NULL, status INTEGER, outcome TEXT NOT NULL,
 version INTEGER REFERENCES grid_version(id) ON DELETE SET NULL,
 success TEXT, error TEXT, etag TEXT, modified TEXT);
CREATE INDEX IF NOT EXISTS attempt_lookup ON attempt(workspace,target,id);
CREATE TABLE IF NOT EXISTS review (
 id TEXT PRIMARY KEY, workspace TEXT REFERENCES workspace(key) ON DELETE CASCADE,
 decision TEXT NOT NULL, document TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS review_lookup ON review(workspace,decision);
CREATE TABLE IF NOT EXISTS review_run (
 review TEXT REFERENCES review(id) ON DELETE CASCADE,
 version INTEGER REFERENCES grid_version(id) ON DELETE NO ACTION,
 PRIMARY KEY(review,version));
CREATE INDEX IF NOT EXISTS run_lookup ON review_run(version);
"""


def encode(obj: object) -> str:
    """Canonical JSON for local reproducibility."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint(obj: object) -> str:
    return hashlib.sha256(encode(obj).encode()).hexdigest()


class Archive:
    """Bind every query to one workspace, including retained versions."""

    def __init__(self, db: sqlite3.Connection, key: str):
        self.db, self.key = db, key

    def mapping(self, asset: str) -> dict | None:
        row = self.db.execute(
            "SELECT * FROM mapping WHERE workspace=? AND asset=? ORDER BY id DESC LIMIT 1",
            (self.key, asset),
        ).fetchone()
        return dict(row) if row else None

    def locate(self, asset: str, geometry: str, cell: str, now: datetime) -> int:
        old = self.mapping(asset)
        if old and old["geometry"] == geometry and old["cell"] == cell:
            self.db.execute(
                "UPDATE mapping SET checked=? WHERE id=? AND workspace=?",
                (utc(now), old["id"], self.key),
            )
            return int(old["id"])
        return int(
            self.db.execute(
                "INSERT INTO mapping(workspace,asset,geometry,cell,checked,created) VALUES(?,?,?,?,?,?)",
                (self.key, asset, geometry, cell, utc(now), utc(now)),
            ).lastrowid
            or 0
        )

    def remember(self, cell: str, payload: dict, now: datetime) -> int:
        issued, rows = parse(payload)
        digest = fingerprint(payload)
        self.db.execute(
            """INSERT INTO grid_version(workspace,cell,issued,seen,fingerprint,parser,payload,intervals)
          VALUES(?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
            (
                self.key,
                cell,
                issued,
                utc(now),
                digest,
                PARSER,
                encode(payload),
                encode(rows),
            ),
        )
        return int(
            self.db.execute(
                "SELECT id FROM grid_version WHERE workspace=? AND cell=? AND fingerprint=? AND parser=?",
                (self.key, cell, digest, PARSER),
            ).fetchone()[0]
        )

    def runs(self, cell: str, now: datetime) -> list[dict]:
        """Issue order prevents a delayed older response superseding newer data."""
        return [
            dict(row)
            for row in self.db.execute(
                """SELECT id,cell,issued,seen,fingerprint,parser,intervals FROM grid_version
                WHERE workspace=? AND cell=? AND seen<=? AND (issued IS NULL OR issued<=?)
                ORDER BY coalesce(issued,seen) DESC, seen DESC, id DESC""",
                (self.key, cell, utc(now), utc(now)),
            )
        ]

    def last(self, target: str, now: datetime) -> dict:
        row = self.db.execute(
            "SELECT * FROM attempt WHERE workspace=? AND target=? AND checked<=? ORDER BY checked DESC,id DESC LIMIT 1",
            (self.key, target, utc(now)),
        ).fetchone()
        return dict(row) if row else {}

    def record(
        self,
        target: str,
        now: datetime,
        status: int | None,
        version: int | None = None,
        error: str | None = None,
        etag: str | None = None,
        modified: str | None = None,
    ) -> None:
        previous = self.last(target, now)
        if status == 304 and not error:
            version = previous.get("version")
            if not version:
                raise ValueError("No cached version")
            etag, modified = (
                etag or previous.get("etag"),
                modified or previous.get("modified"),
            )
        if (
            version is not None
            and not self.db.execute(
                "SELECT 1 FROM grid_version WHERE workspace=? AND cell=? AND id=?",
                (self.key, target, version),
            ).fetchone()
        ):
            raise ValueError("Unknown version")
        outcome = "failed" if error else "unchanged" if status == 304 else "ok"
        if error:
            version, etag, modified = (
                previous.get(k) for k in ("version", "etag", "modified")
            )
        self.db.execute(
            """INSERT INTO attempt(workspace,target,checked,status,outcome,version,success,error,etag,modified)
              VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                self.key,
                target,
                utc(now),
                status,
                outcome,
                version,
                previous.get("success") if error else utc(now),
                error,
                etag,
                modified,
            ),
        )
        self.db.execute(
            """DELETE FROM attempt WHERE workspace=? AND target=? AND id NOT IN
             (SELECT id FROM attempt WHERE workspace=? AND target=? ORDER BY id DESC LIMIT 64)""",
            (self.key, target, self.key, target),
        )

    def prune(self, cell: str) -> None:
        """Keep eight most recent runs per cell plus every frozen reference."""
        self.db.execute(
            """DELETE FROM grid_version WHERE workspace=? AND cell=?
        AND id NOT IN (SELECT id FROM grid_version WHERE workspace=? AND cell=?
          ORDER BY coalesce(issued,seen) DESC,id DESC LIMIT 8)
        AND NOT EXISTS (SELECT 1 FROM review_run WHERE version=grid_version.id)""",
            (self.key, cell, self.key, cell),
        )

    def freeze(
        self,
        decision: datetime,
        zone: str,
        start: datetime,
        end: datetime,
        mappings: dict[str, int],
        versions: list[int],
        eligible: list[str],
        excluded: dict[str, str],
        revision: str,
        **details: object,
    ) -> dict:
        ZoneInfo(zone)
        if utc(end) <= utc(start) or set(eligible) & set(excluded):
            raise ValueError("Invalid review")
        ids = {
            r[0]: r[1]
            for r in self.db.execute(
                "SELECT id,asset FROM mapping WHERE workspace=?", (self.key,)
            )
        }
        if any(ids.get(i) != a for a, i in mappings.items()):
            raise ValueError("Unknown mapping")
        uid = uuid4().hex
        doc = dict(
            id=uid,
            decision=utc(decision),
            zone=zone,
            start=utc(start),
            end=utc(end),
            mappings=mappings,
            versions=sorted(set(versions)),
            eligible=eligible,
            excluded=excluded,
            revision=revision,
            **details,
        )
        self.db.execute(
            "INSERT INTO review VALUES(?,?,?,?)",
            (uid, self.key, utc(decision), encode(doc)),
        )
        for version in set(versions):
            if not self.db.execute(
                """INSERT INTO review_run SELECT ?,id FROM grid_version WHERE id=? AND workspace=? AND seen<=?""",
                (uid, version, self.key, utc(decision)),
            ).rowcount:
                raise ValueError("Unavailable version")
        return doc

    def read(self, uid: str) -> dict:
        row = self.db.execute(
            "SELECT document FROM review WHERE workspace=? AND id=?", (self.key, uid)
        ).fetchone()
        if not row:
            raise ValueError("Unknown review")
        return dict(json.loads(row[0]))


def disable(a: Archive, now: datetime) -> None:
    a.db.execute("DELETE FROM watch_rule WHERE workspace=?", (a.key,))
    a.db.execute(
        "UPDATE episode SET closed=?,state='Disabled' WHERE workspace=? AND closed IS NULL",
        (utc(now), a.key),
    )
