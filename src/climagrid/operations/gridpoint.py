"""Lossless NWS wind intervals. No interpolation or daily indicator inputs."""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone

PARSER = "nws-wind/1"
UNITS = {"wmoUnit:km_h-1": 3.6, "wmoUnit:m_s-1": 1.0}
_DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")


def instant(value: str | datetime) -> datetime:
    """Reject floating local times, including dates without offsets."""
    if isinstance(value, str):
        value = datetime.fromisoformat(
            value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else "")
        )
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Expected a timestamp with UTC offset")
    return value.astimezone(timezone.utc)


def utc(value: str | datetime) -> str:
    """Use a fixed precision for comparisons in SQLite."""
    return instant(value).isoformat(timespec="microseconds")


def _support(value: str) -> tuple[datetime, datetime]:
    start, duration = value.split("/")
    match = _DURATION.fullmatch(duration)
    if not match:
        raise ValueError("Invalid grid duration")
    d, h, m, s = (int(x or 0) for x in match.groups())
    delta = timedelta(days=d, hours=h, minutes=m, seconds=s)
    if delta <= timedelta(0):
        raise ValueError("Empty interval")
    t = instant(start)
    return t, t + delta


def parse(payload: dict) -> tuple[str | None, list[dict]]:
    """Normalize wind only. The archive retains other fields verbatim."""
    props = payload.get("properties")
    if not isinstance(props, dict):
        raise ValueError("Missing grid properties")
    issued = utc(props["updateTime"]) if props.get("updateTime") else None
    intervals = []
    for field in ("windGust", "windSpeed"):
        if field not in props:
            continue
        layer = props[field]
        unit = layer.get("uom")
        if unit not in UNITS:
            raise ValueError(f"Unsupported {field} unit")
        values = layer["values"]
        if not isinstance(values, list) or len(values) > 2000:
            raise ValueError("Invalid grid layer")
        seen = set()
        rows = []
        for item in values:
            start, end = _support(item["validTime"])
            raw = item["value"]
            if raw is not None and (
                type(raw) not in (int, float) or not math.isfinite(raw) or raw < 0
            ):
                raise ValueError("Invalid wind value")
            key = start, end, raw
            if key in seen:
                continue
            seen.add(key)
            rows.append(
                dict(
                    field=field,
                    start=utc(start),
                    end=utc(end),
                    original=raw,
                    original_unit=unit,
                    value=None if raw is None else raw / UNITS[unit],
                    unit="m/s",
                    quality="missing" if raw is None else "ok",
                )
            )
        active: list[dict] = []
        for row in sorted(rows, key=lambda r: r["start"]):
            active = [a for a in active if a["end"] > row["start"]]
            for other in active:
                if other["value"] != row["value"]:
                    row["quality"] = other["quality"] = "conflict"
            active.append(row)
            intervals.append(row)
    if not intervals:
        raise ValueError("No wind intervals")
    return issued, intervals


def window(
    rows: list[dict], start: datetime, end: datetime, field: str = "windGust"
) -> dict:
    """Union exact support once. Retain possible peaks at clipped boundaries."""
    start, end = instant(start), instant(end)
    if end <= start:
        raise ValueError("Empty window")
    cursor = start
    seconds = 0.0
    count = 0
    peak = None
    possible = None
    support = None
    flags = set()
    for row in sorted(rows, key=lambda r: r["start"]):
        if row["field"] != field:
            continue
        a, b = instant(row["start"]), instant(row["end"])
        if b <= start or a >= end:
            continue
        count += 1
        if row["quality"] != "ok":
            flags.add(row["quality"])
            continue
        v = row["value"]
        if a < start or b > end:
            flags.add("ambiguous")
            possible = v if possible is None else max(possible, v)
            continue
        seconds += max(0, (b - max(a, cursor)).total_seconds())
        cursor = max(b, cursor)
        if peak is None or v > peak:
            peak, support = v, [row["start"], row["end"]]
    total = (end - start).total_seconds()
    return dict(
        peak=peak,
        support=support,
        possible=possible,
        intervals=count,
        flags=sorted(flags),
        hours=seconds / 3600,
        unknown=(total - seconds) / 3600,
        complete=seconds == total and not flags,
    )
