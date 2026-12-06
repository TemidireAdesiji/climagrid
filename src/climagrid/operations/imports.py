"""Validate a complete CSV before applying any changes to a utility workspace."""

from __future__ import annotations

import csv
import io
import math
from datetime import datetime, timezone

from climagrid.assets.registry import REQUIRED_COLUMNS

MAX_ASSETS = 1_000
MAX_OBSERVATIONS = 50_000
MAX_FILE_BYTES = 2 * 1024 * 1024

ASSET_TEMPLATE = (
    "asset_id,name,asset_type,area,lat,lon,voltage_kv,install_year\n"
    "EX-001,Example transformer,transformer,North district,35.68,-105.92,12.47,2014\n"
)
WEATHER_TEMPLATE = (
    "asset_id,timestamp,temperature_c,wind_m_s,solar_w_m2,precip_mm_h,soil_moisture_pct\n"
    "EX-001,2025-08-18T14:00:00Z,30,3.2,620,0,18\n"
    "EX-001,2025-08-18T15:00:00Z,32,3.0,680,0,18\n"
)
# Field units match the hourly feature inputs. Ranges screen obvious unit errors.
MEASURES = {
    "temperature_c": (-100, 75),
    "wind_m_s": (0, 150),
    "solar_w_m2": (0, 2000),
    "precip_mm_h": (0, 500),
    "soil_moisture_pct": (0, 100),
}
ALIASES = {
    "hrrr_temperature_2m": "temperature_c",
    "nasa_temperature_2m": "temperature_c",
    "hrrr_wind_speed_10m": "wind_m_s",
    "nasa_wind_speed_10m": "wind_m_s",
    "hrrr_solar_irradiance_ghi": "solar_w_m2",
    "nasa_solar_irradiance_ghi": "solar_w_m2",
    "hrrr_precipitation_rate": "precip_mm_h",
    "nasa_precipitation": "precip_mm_h",
    "nrcs_soil_moisture_pct": "soil_moisture_pct",
}


class ImportProblem(ValueError):
    """A validation error suitable for an operator to correct in the source file."""


def _number(value: str, label: str, lo: float, hi: float) -> float:
    try:
        number = float(value)
    except ValueError:
        raise ImportProblem(f"{label} must be a number.") from None
    if not math.isfinite(number) or not lo <= number <= hi:
        raise ImportProblem(f"{label} must be between {lo:g} and {hi:g}.")
    return number


def _field(value: str, label: str, limit: int) -> str:
    if len(value) > limit or any(ord(char) < 32 for char in value):
        raise ImportProblem(f"{label} must be one line of at most {limit} characters.")
    return value


def _asset(row: dict[str, str]) -> dict:
    record: dict = {
        "asset_id": row["asset_id"],
        "lat": _number(row["lat"], "lat", -90, 90),
        "lon": _number(row["lon"], "lon", -180, 180),
    }
    for column in ("name", "area", "asset_type", "manufacturer"):
        if row.get(column):
            record[column] = _field(row[column], column, 160)
    if row.get("voltage_kv"):
        record["voltage_kv"] = _number(row["voltage_kv"], "voltage_kv", 0, 1500)
    if row.get("install_year"):
        year = _number(row["install_year"], "install_year", 1800, 2200)
        if not year.is_integer():
            raise ImportProblem("install_year must be a whole year.")
        record["install_year"] = int(year)
    return record


def _observation(row: dict[str, str]) -> dict:
    try:
        # The explicit Z replacement keeps Python 3.10 compatible.
        value = row["timestamp"]
        date = datetime.fromisoformat(
            value.removesuffix("Z") + "+00:00" if value.endswith("Z") else value
        )
        if date.utcoffset() is None:
            raise ValueError
        hour = date.astimezone(timezone.utc)
        if (
            not 1900 <= hour.year <= 2200
            or hour.minute
            or hour.second
            or hour.microsecond
        ):
            raise ValueError
    except (ValueError, OverflowError):
        raise ImportProblem(
            "timestamp must be a 1900–2200 ISO 8601 hour with timezone, e.g. 2025-08-18T14:00:00Z."
        ) from None
    record: dict = {
        "asset_id": row["asset_id"],
        "timestamp": hour.isoformat().replace("+00:00", "Z"),
    }
    for column, bounds in MEASURES.items():
        if row.get(column):
            record[column] = _number(row[column], column, *bounds)
    if len(record) == 2:
        raise ImportProblem("Supply at least one weather measurement for this hour.")
    return record


def parse_upload(contents: bytes, *, weather: bool) -> list[dict]:
    if len(contents) > MAX_FILE_BYTES:
        raise ImportProblem("Files must be 2 MiB or smaller.")
    try:
        source = contents.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ImportProblem("Save the CSV using UTF-8 encoding.") from None
    if "\x00" in source:
        raise ImportProblem("The file contains a binary character. Upload a UTF-8 CSV.")
    reader = csv.reader(io.StringIO(source, newline=""), strict=True)
    try:
        raw_header = next(reader, None)
        if not raw_header:
            raise ImportProblem(
                "The file is empty. Include a header row and at least one record."
            )
        columns = [col.strip().lower() for col in raw_header]
        if weather:
            columns = [ALIASES.get(col, col) for col in columns]
        if "" in columns or len(columns) != len(set(columns)):
            raise ImportProblem(
                "Use a unique, nonempty header for each field and one column per measure."
            )
        required = {"asset_id", "timestamp"} if weather else REQUIRED_COLUMNS
        missing = sorted(required.difference(columns))
        if missing:
            raise ImportProblem(f"Missing required columns: {', '.join(missing)}.")
        if weather and not set(columns).intersection(MEASURES):
            raise ImportProblem(
                f"Include a weather measurement column: {', '.join(MEASURES)}."
            )
        records = []
        seen = set()
        for values in reader:
            if not values or all(not value.strip() for value in values):
                continue
            try:
                if len(values) != len(columns):
                    raise ImportProblem("The column count differs from the header.")
                row = dict(zip(columns, (v.strip() for v in values), strict=True))
                asset_id = _field(row["asset_id"], "asset_id", 128)
                if not asset_id:
                    raise ImportProblem("asset_id is required.")
                record = _observation(row) if weather else _asset(row)
                key = (asset_id, record.get("timestamp"))
                if key in seen:
                    raise ImportProblem(
                        "Duplicate asset and hour."
                        if weather
                        else "Duplicate asset_id."
                    )
                seen.add(key)
                records.append(record)
                if len(records) > (MAX_OBSERVATIONS if weather else MAX_ASSETS):
                    raise ImportProblem("The file exceeds the workspace row limit.")
            except ImportProblem as exc:
                raise ImportProblem(f"Row {reader.line_num}: {exc}") from exc
    except csv.Error as exc:
        raise ImportProblem(f"Row {reader.line_num}: invalid CSV ({exc}).") from exc
    if not records:
        raise ImportProblem("The CSV contains headers but no data rows.")
    return records
