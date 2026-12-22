"""Routes registered only for explicit loopback workstation mode."""

from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel, Field

from .provider import Provider


class Approval(BaseModel):
    approval: str = Field(min_length=64, max_length=64)


class Schedule(BaseModel):
    approval: str | None = None
    minutes: int | None = Field(default=None, ge=15, le=1440)
    age: float | None = Field(default=None, gt=0, allow_inf_nan=False)


def register(app: FastAPI, provider: Provider, key: str) -> None:
    """Use a fixed, server-owned workstation workspace."""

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
