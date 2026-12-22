"""Same-origin HTTP interface for a locally hosted operations workspace."""

from __future__ import annotations

import asyncio
import time as clock
from contextlib import asynccontextmanager, suppress
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal

import requests
from fastapi import (
    Depends,
    FastAPI,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from climagrid.evaluation import reference_archive, reference_checks
from climagrid.exchange import exposure_geojson, point_assets
from climagrid.sources.nasa_power import NasaPowerAdapter

from .cartography import RasterBasemap
from .imports import (
    ALIASES,
    ASSET_TEMPLATE,
    MAX_FILE_BYTES,
    WEATHER_TEMPLATE,
    ImportProblem,
    parse_upload,
)
from .local import register
from .provider import Provider
from .reports import csv_report, html_report, pdf_renderer, report_assets
from .store import DemoFull, WorkspaceChanged, WorkspaceStore, cached_demo

Mode = Literal["demo", "utility"]
COOKIE = "climagrid_workspace"
# A file plus room for the multipart envelope. Reject oversized bodies before parsing.
MAX_BODY = MAX_FILE_BYTES + 65536


class Selection(BaseModel):
    mode: Mode


class Inspection(BaseModel):
    asset_id: str = Field(min_length=1, max_length=128)
    status: Literal["open", "scheduled", "complete"]
    note: str = Field(max_length=4000)
    planned_date: date | None = None
    mode: Mode
    previous_update: str | None


class PublicWeather(BaseModel):
    asset_id: str = Field(min_length=1, max_length=128)
    end_date: date


def find_frontend() -> Path:
    return Path(__file__).parent / "static"


def create_app(
    directory: Path,
    static_dir: Path | None = None,
    *,
    local_workspace: bool = False,
    public_demo: bool = False,
    basemap_path: Path | None = None,
) -> FastAPI:
    if basemap_path and not local_workspace:
        raise ValueError(
            "--basemap requires --local-workspace on a trusted workstation."
        )
    basemap = RasterBasemap(basemap_path) if basemap_path else None
    if public_demo and local_workspace:
        raise ValueError("Public and workstation modes are mutually exclusive.")
    store = WorkspaceStore(directory, public=public_demo)
    if not local_workspace:
        # Prepare once before accepting concurrent first visits. Inspection
        # records are overlaid separately for each browser session.
        cached_demo()
        pdf_renderer()

    def payload(key: str, mode: Mode | None = None) -> dict:
        snapshot = store.snapshot(key, mode)
        return {
            **snapshot,
            "basemap": basemap.info
            if basemap and snapshot["mode"] == "utility"
            else None,
            "public_demo": public_demo,
            "pdf_available": not public_demo and pdf_renderer() is not None,
            "storage_mode": "workstation" if local_workspace else "browser",
        }

    provider = Provider(store) if local_workspace else None

    async def sweep():
        while True:
            await asyncio.sleep(60)
            if provider:
                await asyncio.to_thread(provider.tick, store.local_session())
            else:
                await asyncio.to_thread(store.expire)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if not public_demo and not provider:
            yield
            return
        store.expire()
        task = asyncio.create_task(sweep())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = FastAPI(
        lifespan=lifespan,
        title="ClimaGrid Operations",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    if provider:
        register(app, provider, store.local_session())
        app.add_middleware(
            TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"]
        )

    # One process per public instance. Global budgets also bound anonymous
    # traffic when a proxy masks client addresses or cookies are discarded.
    minute = 0
    reads = writes = active = 0

    @app.exception_handler(DemoFull)
    async def busy(_request: Request, _exc: DemoFull):
        return JSONResponse({"detail": "Demo at capacity. Try again later."}, 503)

    @app.exception_handler(RequestValidationError)
    async def invalid_body(_request: Request, _exc: RequestValidationError):
        return JSONResponse(
            {"detail": "Check the submitted fields and try again."}, 422
        )

    @app.middleware("http")
    async def boundaries(request: Request, call_next):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            # No cross-origin API and no browser-simple mutation requests. This
            # also protects localhost when a different web page submits a form.
            if request.headers.get("x-climagrid-request") != "workspace":
                return JSONResponse(
                    {"detail": "Open this action in the ClimaGrid workspace."}, 403
                )
            length = request.headers.get("content-length", "")
            if not length.isdigit() or int(length) > MAX_BODY:
                return JSONResponse(
                    {
                        "detail": "Requests require a length and a file of 2 MiB or less."
                    },
                    413,
                )
        nonlocal minute, reads, writes, active
        limited = (
            public_demo
            and request.url.path.startswith("/api/")
            and request.url.path != "/api/health"
        )
        if limited:
            if (
                request.headers.get("sec-fetch-site") == "cross-site"
                and request.method != "GET"
            ):
                return JSONResponse({"detail": "Use the demo directly."}, 403)
            if request.url.path in {
                "/api/weather/nasa-power",
                "/api/reports/maintenance.pdf",
            }:
                return JSONResponse({"detail": "Unavailable on the public demo."}, 403)
            window = int(clock.monotonic() // 60)
            if window != minute:
                minute, reads, writes = window, 0, 0
            write = request.method != "GET"
            if active >= 4 or reads >= 300 or (write and writes >= 45):
                return JSONResponse(
                    {"detail": "Demo busy. Retry in one minute."},
                    429,
                    headers={"Retry-After": "60"},
                )
            reads += 1
            writes += int(write)
            active += 1
        try:
            response = await call_next(request)
        finally:
            if limited:
                active -= 1
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = (
            "geolocation=(), microphone=(), camera=()"
        )
        # Allow hosting inside the authenticated Cloud preview. API responses
        # remain same-origin and are excluded from shared caches.
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
            "object-src 'none'; base-uri 'none'; form-action 'self'"
        )
        if public_demo:
            response.headers["Content-Security-Policy"] += "; frame-ancestors 'none'"
            response.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(ImportProblem)
    async def invalid_import(_request: Request, exc: ImportProblem):
        return JSONResponse({"detail": str(exc)}, 422)

    @app.exception_handler(WorkspaceChanged)
    async def stale_edit(_request: Request, _exc: WorkspaceChanged):
        return JSONResponse(
            {
                "detail": "This workspace changed in another tab. Reload to see the latest records before saving."
            },
            409,
        )

    def session(request: Request, response: Response) -> str:
        if local_workspace:
            return store.local_session()
        cookie = "__Host-climagrid" if public_demo else COOKIE
        key, token = store.session(request.cookies.get(cookie))
        if token:
            response.set_cookie(
                cookie,
                token,
                httponly=True,
                samesite="lax",
                secure=public_demo or request.url.scheme == "https",
                path="/",
                max_age=3600 if public_demo else 60 * 60 * 24 * 365,
            )
        return key

    if basemap:

        @app.get("/api/basemap/{z}/{x}/{y}")
        def map_tile(z: int, x: int, y: int):
            assert basemap is not None
            tile = basemap.tile(z, x, y)
            return (
                Response(tile, media_type=basemap.media)
                if tile
                else Response(status_code=204)
            )

    if public_demo:

        @app.post("/api/workspace/reset")
        def reset(key: str = Depends(session)):
            store.reset(key)
            return payload(key)

    @app.get("/api/evaluation")
    def evaluation():
        return reference_checks()

    @app.get("/api/evaluation.zip")
    def evaluation_download():
        return attachment(
            reference_archive(), "application/zip", "climagrid-evaluation.zip"
        )

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/workspace")
    def workspace(key: str = Depends(session)):
        return payload(key)

    @app.post("/api/workspace/select")
    def select(selection: Selection, key: str = Depends(session)):
        store.select(key, selection.mode)
        return payload(key, selection.mode)

    @app.get("/api/templates/{kind}.csv")
    def template(
        kind: Literal["assets", "weather", "forecast"], key: str = Depends(session)
    ):
        text = ASSET_TEMPLATE if kind == "assets" else WEATHER_TEMPLATE
        if kind == "forecast":
            text = store.forecast_template(key)
        return attachment(text, "text/csv", f"climagrid-{kind}-template.csv")

    @app.post("/api/import/{kind}")
    def upload(
        kind: Literal["assets", "weather", "forecast"],
        file: Annotated[UploadFile, File()],
        id_field: str = "asset_id",
        key: str = Depends(session),
    ):
        contents = file.file.read(MAX_FILE_BYTES + 1)
        if kind == "assets" and (file.filename or "").lower().endswith(
            (".geojson", ".json")
        ):
            rows = point_assets(contents, id_field)
        else:
            rows = parse_upload(contents, weather=kind != "assets")
        store.import_records(key, rows, kind=kind)
        return payload(key, "utility")

    @app.post("/api/weather/nasa-power")
    def public_weather(body: PublicWeather, key: str = Depends(session)):
        snapshot = store.snapshot(key, "utility")
        target = next(
            (a for a in snapshot["assets"] if a["asset_id"] == body.asset_id), None
        )
        if target is None:
            raise HTTPException(
                404, "This asset is no longer in the utility inventory."
            )
        today = datetime.now(timezone.utc).date()
        if not date(2001, 1, 7) <= body.end_date < today:
            raise ImportProblem(
                "Choose a completed UTC day from January 7, 2001 onward."
            )
        end = datetime.combine(body.end_date, time(23), timezone.utc)
        start = datetime.combine(
            body.end_date - timedelta(days=6), time(), timezone.utc
        )
        try:
            frame = NasaPowerAdapter(timeout=18).fetch_point(
                target["lat"], target["lon"], start, end
            )
        except (requests.RequestException, KeyError, ValueError, StopIteration) as exc:
            raise HTTPException(
                502,
                "NASA POWER could not return weather for this period. Try another date or import a weather CSV.",
            ) from exc
        measures = [col for col in frame if isinstance(col, str) and col in ALIASES]
        rows = []
        for record in frame.to_dict("records"):
            # NASA POWER reports hourly shortwave energy in Wh/m². For each
            # one-hour interval its numerical value equals the mean W/m².
            values = {
                ALIASES[col]: float(record[col])
                for col in measures
                if record[col] == record[col]
            }
            if values:
                rows.append(
                    {
                        "asset_id": body.asset_id,
                        "timestamp": record["timestamp"]
                        .isoformat()
                        .replace("+00:00", "Z"),
                        **values,
                    }
                )
        if not rows:
            raise ImportProblem(
                "NASA POWER has no hourly measurements for this location and period yet."
            )
        store.import_records(
            key,
            rows,
            kind="weather",
            source="NASA POWER",
            expected_location=(body.asset_id, target["lat"], target["lon"]),
        )
        return payload(key, "utility")

    @app.patch("/api/inspections")
    def inspection(body: Inspection, key: str = Depends(session)):
        if body.status == "scheduled" and body.planned_date is None:
            raise ImportProblem("Choose a planned inspection date.")
        try:
            store.record_inspection(
                key,
                body.asset_id,
                body.status,
                body.note,
                body.mode,
                body.planned_date.isoformat()
                if body.planned_date and body.status == "scheduled"
                else None,
                body.previous_update,
            )
        except KeyError as exc:
            raise HTTPException(404, "Asset not found in this workspace.") from exc
        return payload(key, body.mode)

    @app.get("/api/reports/maintenance.{extension}")
    def report(
        extension: Literal["csv", "html", "pdf", "geojson"],
        mode: Mode,
        scope: Literal["all", "priority", "scheduled"] = "priority",
        key: str = Depends(session),
    ):
        snapshot = store.snapshot(key, mode)
        stamp = (snapshot["as_of"] or "undated")[:10]
        filename = f"climagrid-{mode}-{scope}-{stamp}.{extension}"
        if extension == "geojson":
            layer = {**snapshot, "assets": report_assets(snapshot, scope)}
            return attachment(exposure_geojson(layer), "application/geo+json", filename)
        if extension == "csv":
            return attachment(csv_report(snapshot, scope), "text/csv", filename)
        brief = html_report(snapshot, scope)
        if extension == "pdf":
            renderer = pdf_renderer()
            if renderer is None:
                raise HTTPException(
                    503,
                    "PDF rendering is unavailable. Download the printable HTML brief.",
                )
            return attachment(
                renderer(string=brief).write_pdf(), "application/pdf", filename
            )
        return attachment(brief, "text/html", filename)

    directory_ui = static_dir or find_frontend()
    if (directory_ui / "index.html").is_file():
        app.mount("/", StaticFiles(directory=directory_ui, html=True), name="dashboard")
    else:

        @app.get("/")
        def build_instructions():
            return PlainTextResponse(
                "Build the dashboard from the checkout with npm ci --prefix web and npm run build --prefix web, then restart the server.",
                status_code=503,
            )

    return app


def attachment(text: str | bytes, mime: str, filename: str) -> Response:
    return Response(
        text,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
