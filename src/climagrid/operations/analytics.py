"""Auditable screening results for a single utility workspace.

The operational score is a daily screening policy layered over ClimaGrid's
physical features. The separate fleet-relative percentile comes from the
package's existing inspection-report engine.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd

from climagrid.features.conductor_sag import ConductorSagIndex
from climagrid.features.ice_loading import IceLoadingRisk
from climagrid.features.soil import SoilSaturationIndex
from climagrid.features.thermal import ThermalStressIndex
from climagrid.forecasting.baselines import PersistenceForecaster
from climagrid.forecasting.config import ForecastConfig
from climagrid.outputs.report import rank_assets

Record = dict[str, Any]
WEATHER = (
    "temperature_c",
    "wind_m_s",
    "solar_w_m2",
    "precip_mm_h",
    "soil_moisture_pct",
)
LINE_TYPES = {"transmission_line", "distribution_line", "overhead_line"}
# Wind and solar must be supplied for the sag proxy. The desk never inherits
# the engine's calm-wind/default-irradiance assumptions for missing observations.
FEATURE_INFO = {
    "feat_heat_hours_above_35c": (
        "Heat exposure",
        "h",
        "Ambient heat screen",
        "Review recent temperature and load records. Check cooling condition during the next inspection.",
    ),
    "feat_conductor_sag_index": (
        "Conductor sag",
        "index",
        "IEEE 738 simplified heat balance",
        "Review clearance patrol records and loading for this span. Verify any clearance concern in the field.",
    ),
    "feat_soil_saturation_index": (
        "Soil saturation",
        "index",
        "Soil moisture screening proxy",
        "Review site access, drainage and recent foundation observations before scheduling a field visit.",
    ),
    "feat_ice_loading_risk": (
        "Ice loading",
        "index",
        "ASCE 7-22 inspired weather screen",
        "Review freezing precipitation reports and patrol observations for this span with the line supervisor.",
    ),
}
METHODOLOGY = (
    "For each UTC day, the screening score is 100 times the largest available "
    "applicable indicator, rounded to the nearest integer. Heat exposure uses "
    "the fraction of 24 hourly temperatures above 35 °C and requires all 24 hours. "
    "Soil saturation uses measured volumetric moisture, scaled between 12% and 40%. "
    "Overhead lines also use peak simplified conductor sag and ice-loading indices "
    "when all required weather inputs are present. Daily peaks are based on supplied "
    "samples. Unknown inputs are excluded. Low is 0–39, elevated is 40–69 and high "
    "is 70–100. These are pilot review thresholds. Indicators describe environmental "
    "exposure and do not estimate failure probability, design loads or actual clearance. "
    "Fleet means include only scored assets on each date."
)


def _number(value: Any, digits: int = 3) -> float | None:
    return None if pd.isna(value) else round(float(value), digits)


def _band(score: int | None) -> str:
    if score is None:
        return "unknown"
    if score >= 70:
        return "high"
    return "elevated" if score >= 40 else "low"


def _normalized_weather(rows: Sequence[Record], known: set[str]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    if not {"asset_id", "timestamp"}.issubset(df):
        raise ValueError("Weather records require asset_id and timestamp.")
    if not df["asset_id"].isin(known).all():
        raise ValueError("Weather records refer to assets outside the registry.")
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, format="ISO8601")
    if (
        df["timestamp"].isna().any()
        or not df["timestamp"].eq(df["timestamp"].dt.floor("h")).all()
    ):
        raise ValueError("Weather timestamps must identify whole UTC hours.")
    if df.duplicated(["asset_id", "timestamp"]).any():
        raise ValueError("An asset has multiple observations for the same UTC hour.")
    for col in WEATHER:
        df[col] = pd.to_numeric(df.get(col, np.nan), errors="raise")
    data = df[list(WEATHER)]
    if np.isinf(data.to_numpy(dtype=float)).any() or data.isna().all(axis=1).any():
        raise ValueError("Each weather row needs at least one finite measurement.")
    return df.sort_values(["asset_id", "timestamp"])


def _daily(weather: pd.DataFrame, types: dict[str, str]) -> pd.DataFrame:
    if weather.empty:
        return pd.DataFrame()
    temp, wind, solar, precip, soil = WEATHER
    frame = weather.copy()
    # A one-hour feature window yields exactly one hour per unique sample.
    # Aggregate within each UTC day. Gaps may never become cool/zero hours.
    thermal = ThermalStressIndex(temp_col=temp, rolling_window_h=1).compute(
        frame[[temp]]
    )
    frame["thermal_factor"] = thermal["feat_thermal_aging_factor"].where(
        frame["asset_id"].map(types).eq("transformer")
    )
    frame["feat_heat_hours_above_35c"] = thermal["feat_heat_hours_above_35c"].where(
        frame[temp].notna()
    )
    sat = SoilSaturationIndex(soil_col=soil).compute(frame[[soil]])
    frame["feat_soil_saturation_index"] = sat["feat_soil_saturation_index"]
    line = frame["asset_id"].map(types).isin(LINE_TYPES)
    sag = ConductorSagIndex(temp_col=temp, wind_col=wind, solar_col=solar).compute(
        frame
    )
    frame["feat_conductor_sag_index"] = sag["feat_conductor_sag_index"].where(
        line & frame[[temp, wind, solar]].notna().all(axis=1)
    )
    ice = IceLoadingRisk(temp_col=temp, wind_col=wind, precip_col=precip).compute(frame)
    frame["feat_ice_loading_risk"] = ice["feat_ice_loading_risk"].where(
        line & frame[[temp, wind, precip]].notna().all(axis=1)
    )
    frame["date"] = frame["timestamp"].dt.strftime("%Y-%m-%d")
    grouped = frame.groupby(["date", "asset_id"], sort=True)
    daily = grouped[list(FEATURE_INFO)].max()
    heat = "feat_heat_hours_above_35c"
    daily[heat] = grouped[heat].sum(min_count=24)
    daily["samples"] = grouped.size()
    daily["thermal_factor"] = grouped["thermal_factor"].max()
    daily["temperature_c"] = grouped[temp].max()
    daily["soil_moisture_pct"] = grouped[soil].max()
    if "origins" in frame:
        daily["sources"] = grouped["origins"].agg(
            lambda rows: ", ".join(
                sorted(
                    {
                        label
                        for item in rows
                        if isinstance(item, dict)
                        for label in item.values()
                    }
                )
            )
        )
    daily["observed_at"] = grouped["timestamp"].max()
    scaled = daily[list(FEATURE_INFO)].copy()
    scaled[heat] /= 24.0
    daily["score"] = np.floor(scaled.max(axis=1) * 100 + 0.5)
    # Calling idxmax on all-NA rows is undefined across pandas versions.
    daily["driver_key"] = (
        scaled.fillna(-1).idxmax(axis=1).where(daily["score"].notna(), "")
    )
    return daily.reset_index()


def _from_daily(daily: pd.DataFrame) -> tuple[list[Record], dict[str, list[Record]]]:
    """Summarize data with one equal vote per scored asset per day."""
    fleet: list[Record] = []
    by_asset: dict[str, list[Record]] = {}
    if daily.empty:
        return fleet, by_asset
    for date, group in daily.groupby("date", sort=True):
        scores = group["score"].dropna()
        fleet.append(
            {
                "date": date,
                "score": _number(scores.mean(), 1),
                "asset_count": len(scores),
                "high_count": int((scores >= 70).sum()),
                "elevated_count": int(((scores >= 40) & (scores < 70)).sum()),
            }
        )
    for asset_id, group in daily.groupby("asset_id", sort=False):
        points = []
        for row in group.to_dict("records"):
            point: Record = {"date": row["date"], "score": _number(row["score"], 0)}
            key = row.get("driver_key")
            if key in FEATURE_INFO:
                point["driver"] = FEATURE_INFO[key][0]
            points.append(point)
        by_asset[str(asset_id)] = points
    return fleet, by_asset


def _persistence(latest: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    valid = latest.dropna(subset=["score"]).rename(columns={"score": "y_t"})
    if valid.empty:
        return pd.DataFrame()
    model = PersistenceForecaster(ForecastConfig())
    predictions = []
    for horizon in range(1, 8):
        date = (as_of + pd.Timedelta(days=horizon)).strftime("%Y-%m-%d")
        predictions.append(
            pd.DataFrame(
                {
                    "asset_id": valid["asset_id"],
                    "date": date,
                    "score": model.predict(valid, horizon),
                    "driver_key": valid["driver_key"],
                }
            )
        )
    return pd.concat(predictions, ignore_index=True)


def analyze_assets(
    assets: Sequence[Record],
    observations: Sequence[Record],
    *,
    forecast_observations: Sequence[Record] | None = None,
) -> Record:
    """Screen a registry and hourly weather, preserving unsupported assets and dates.

    With no scenario, forecast from the latest fleet observation day using the
    package's persistence baseline. A registry alone gets no environmental scores.
    Caller-owned records are never modified.
    """
    types = {
        asset["asset_id"]: str(asset.get("asset_type") or "other").lower()
        for asset in assets
    }
    if len(types) != len(assets):
        raise ValueError("Asset IDs must be unique.")
    weather = _normalized_weather(observations, set(types))
    daily = _daily(weather, types)
    as_of = None if weather.empty else weather["timestamp"].max()
    latest = pd.DataFrame()
    if as_of is not None:
        latest = daily.loc[daily["date"].eq(as_of.strftime("%Y-%m-%d"))]
    ranked = {}
    if not latest.empty:
        ranked = {
            str(row["asset_id"]): row["priority_score"]
            for row in rank_assets(latest).to_dict("records")
        }
    method = "Awaiting observations"
    future = pd.DataFrame()
    if forecast_observations is not None:
        scenario = _normalized_weather(forecast_observations, set(types))
        if not scenario.empty:
            if as_of is None:
                raise ValueError("A weather scenario requires an observation date.")
            delta = scenario["timestamp"].dt.normalize() - as_of.normalize()
            if not delta.between(pd.Timedelta(days=1), pd.Timedelta(days=7)).all():
                raise ValueError(
                    "Scenario weather must fall within the next seven UTC days."
                )
            future = _daily(scenario, types)
            method = "Weather scenario"
    elif as_of is not None and not latest.empty:
        future = _persistence(latest, as_of)
        if not future.empty:
            method = "Persistence baseline"
    history, history_by_asset = _from_daily(daily)
    forecast, forecast_by_asset = _from_daily(future)
    current = {} if latest.empty else latest.set_index("asset_id").to_dict("index")
    seen = (
        {} if daily.empty else daily.groupby("asset_id")["observed_at"].max().to_dict()
    )
    records = []
    for asset in assets:
        asset_id = asset["asset_id"]
        row = current.get(asset_id, {})
        key = str(row.get("driver_key") or "")
        score = _number(row.get("score"))
        score = None if score is None else int(score)
        metrics = []
        for field, (label, unit, _, _) in FEATURE_INFO.items():
            value = _number(row.get(field))
            if value is not None:
                metrics.append({"label": label, "value": value, "unit": unit})
        aging = row.get("thermal_factor")
        if pd.notna(aging):
            metrics.append(
                {
                    "label": "Modeled thermal aging factor",
                    "value": float(f"{aging:.3g}"),
                    "unit": "× reference",
                }
            )
        peak_temp = _number(row.get("temperature_c"), 1)
        if peak_temp is not None:
            metrics.append(
                {"label": "Peak air temperature", "value": peak_temp, "unit": "°C"}
            )
        moisture = _number(row.get("soil_moisture_pct"), 1)
        if moisture is not None:
            metrics.append(
                {"label": "Peak soil moisture", "value": moisture, "unit": "%"}
            )
        driver, unit, standard, action = FEATURE_INFO.get(
            key,
            (
                "Awaiting data",
                "",
                "",
                "Add hourly weather observations for applicable indicators.",
            ),
        )
        relative = _number(ranked.get(asset_id), 4)
        records.append(
            {
                **asset,
                "name": asset.get("name") or asset_id,
                "asset_type": types[asset_id],
                "area": asset.get("area") or "",
                "score": score,
                "band": _band(score),
                "driver": driver,
                "driver_value": _number(row.get(key)),
                "driver_unit": unit,
                "standard": standard,
                "action": action,
                "metrics": metrics,
                "observed_at": seen[asset_id].isoformat() if asset_id in seen else None,
                "sample_hours": int(row.get("samples", 0)),
                "source": row.get("sources") or "",
                "indicator_count": sum(
                    pd.notna(row.get(field)) for field in FEATURE_INFO
                ),
                "fleet_percentile": relative,
                "history": history_by_asset.get(asset_id, []),
                "forecast": forecast_by_asset.get(asset_id, []),
            }
        )
    return {
        "assets": records,
        "as_of": as_of.isoformat() if as_of is not None else None,
        "history": history,
        "forecast": forecast,
        "forecast_method": method,
        "methodology": METHODOLOGY,
    }
