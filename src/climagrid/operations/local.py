"""Routes registered only for explicit loopback workstation mode."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from climagrid.exchange import reconcile_points

from .archive import Archive, disable
from .findings import Visit, append, evaluate
from .imports import MAX_FILE_BYTES
from .provider import Provider
from .reports import gust_brief
from .review import Plan, automatic_watch, freeze
from .store import WorkspaceChanged


class Approval(BaseModel):
    approval: str = Field(min_length=64, max_length=64)


class Schedule(BaseModel):
    approval: str | None = None
    minutes: int | None = Field(default=None, ge=15, le=1440)
    age: float | None = Field(default=None, gt=0, allow_inf_nan=False)


def register(app: FastAPI, provider: Provider, key: str) -> None:
    """Use a fixed, server-owned workstation workspace."""

    provider.on_refresh = automatic_watch

    def require_utility(db):
        if not db.execute(
            "SELECT 1 FROM workspace WHERE key=? AND mode='utility'", (key,)
        ).fetchone():
            raise WorkspaceChanged

    @app.get("/api/reviews")
    def reviews():
        with provider.store.connect() as db:
            require_utility(db)
            items = [
                dict(r)
                for r in db.execute(
                    "SELECT id,decision FROM review WHERE workspace=? ORDER BY decision DESC,rowid DESC",
                    (key,),
                )
            ]
            rule = db.execute(
                "SELECT config FROM watch_rule WHERE workspace=?", (key,)
            ).fetchone()
            episodes = dict(
                db.execute(
                    "SELECT state,count(*) FROM episode WHERE workspace=? AND closed IS NULL GROUP BY state",
                    (key,),
                )
            )
            return dict(
                active=episodes.get("Active", 0),
                unknown=episodes.get("Unknown", 0),
                items=items,
                rule=Plan.model_validate_json(rule[0]) if rule else None,
            )

    @app.post("/api/reviews")
    def save_review(plan: Plan):
        with provider.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            return freeze(Archive(db, key), provider.clock(), plan)

    @app.post("/api/watch/disable")
    def disable_rule():
        with provider.store.connect() as db:
            require_utility(db)
            disable(Archive(db, key), provider.clock())
        return reviews()

    @app.get("/api/reviews/{uid}")
    def load_review(uid: str):
        with provider.store.connect() as db:
            require_utility(db)
            try:
                return Archive(db, key).read(uid)
            except ValueError as exc:
                raise HTTPException(404, "Review unavailable") from exc

    @app.post("/api/reviews/{uid}/reconcile")
    def reconcile(uid: str, file: UploadFile):
        return reconcile_points(
            file.file.read(MAX_FILE_BYTES + 1), load_review(uid)["eligible"]
        )

    @app.get("/api/reviews/{uid}/findings")
    def results(uid: str):
        doc = load_review(uid)
        with provider.store.connect() as db:
            return evaluate(Archive(db, key), doc, provider.clock())

    @app.post("/api/reviews/{uid}/findings")
    def finding(uid: str, visit: Visit):
        doc = load_review(uid)
        with provider.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            require_utility(db)
            a = Archive(db, key)
            now = provider.clock()
            append(a, doc, visit, now)
            return evaluate(a, doc, now)

    @app.get("/api/reviews/{uid}/brief")
    def brief(uid: str):
        doc = load_review(uid)
        return Response(
            gust_brief(doc),
            media_type="text/html",
            headers={
                "Content-Disposition": f'attachment; filename="gust-{doc["id"]}.html"'
            },
        )

    @app.get("/api/nws")
    def status():
        return provider.describe(key)

    @app.post("/api/nws/refresh")
    def refresh(body: Approval):
        provider.refresh(key, body.approval)
        return status()

    @app.post("/api/nws/schedule")
    def schedule(body: Schedule):
        provider.configure(key, body.approval, body.minutes, body.age)
        return status()
