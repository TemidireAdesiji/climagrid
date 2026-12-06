"""Reproducible, offline Central Washington cooperative scenario.

All asset locations, names and hourly observations below are fictional. Real
town names supply geographic context. No network data or real utility registry
is used. A deterministic weather sequence can be replayed at any time.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from climagrid.operations.analytics import Record, analyze_assets

DEMO_ORIGIN = datetime(2025, 8, 18, tzinfo=timezone.utc)
HISTORY_DAYS = 30
# Fictional crew decisions for the scenario, saved separately in each demo session.
DEMO_INSPECTIONS = (
    (
        "TL-125",
        "scheduled",
        "2025-08-20",
        "2025-08-18T16:20:00+00:00",
        "Add the span to the East Wenatchee clearance patrol.",
    ),
    (
        "SS-139",
        "scheduled",
        "2025-08-21",
        "2025-08-18T17:40:00+00:00",
        "Review drainage at the station approach before the next site visit.",
    ),
    (
        "DL-118",
        "scheduled",
        "2025-08-19",
        "2025-08-17T18:10:00+00:00",
        "Coordinate the site review with the Cashmere feeder patrol.",
    ),
    (
        "RC-109",
        "complete",
        None,
        "2025-08-18T19:30:00+00:00",
        "Crew recorded site access and foundation conditions for follow-up after the next rain.",
    ),
    (
        "TX-132",
        "complete",
        None,
        "2025-08-15T15:00:00+00:00",
        "Cooling condition and recent load records reviewed during the routine visit.",
    ),
)
# Six deliberately displaced points around each service zone. Points represent
# individual locations, never real substations or physical network topology.
_ZONES = (
    ("Icicle", "Leavenworth", 47.587, -120.641),
    ("Peshastin", "Peshastin", 47.534, -120.574),
    ("Mission", "Cashmere", 47.509, -120.479),
    ("Sunnyslope", "Wenatchee", 47.450, -120.342),
    ("Badger", "East Wenatchee", 47.432, -120.212),
    ("Stemilt", "Malaga", 47.317, -120.176),
    ("Pine Canyon", "Waterville", 47.641, -119.993),
    ("Orchard", "Entiat", 47.671, -120.283),
)
_OFFSETS = (
    (0.037, -0.021),
    (-0.024, -0.041),
    (0.002, 0.035),
    (0.025, 0.019),
    (-0.011, 0.012),
    (-0.015, -0.004),
)
_EQUIPMENT = (
    ("transformer", "TX", "Bank"),
    ("distribution_line", "DL", "Feeder"),
    ("substation", "SS", "Station"),
    ("recloser", "RC", "Recloser"),
    ("transmission_line", "TL", "Span"),
    ("capacitor_bank", "CB", "Capacitor"),
)


def _registry() -> list[Record]:
    assets = []
    for z, (prefix, area, lat, lon) in enumerate(_ZONES):
        for i, (dy, dx) in enumerate(_OFFSETS):
            kind, code, suffix = _EQUIPMENT[(i + z) % len(_EQUIPMENT)]
            number = 101 + z * len(_OFFSETS) + i
            assets.append(
                {
                    "asset_id": f"{code}-{number}",
                    "name": f"{prefix} {suffix}",
                    "asset_type": kind,
                    "area": area,
                    "lat": round(lat + dy, 5),
                    "lon": round(lon + dx, 5),
                }
            )
    return assets


def _weather(assets: list[Record]) -> tuple[list[Record], list[Record]]:
    observed: list[Record] = []
    forward: list[Record] = []
    start = DEMO_ORIGIN - timedelta(days=HISTORY_DAYS - 1)
    for day in range(HISTORY_DAYS + 7):
        lead = day - HISTORY_DAYS + 1
        # Moving warm front peaks near forecast day three. Periodic events
        # create distinct inspection histories in the observational scenario.
        front = 8.0 * math.exp(-(((lead - 3.0) / 2.8) ** 2))
        warmth = 2.4 * math.sin(day * 0.54) + 1.2 * math.cos(day * 0.89)
        for hour in range(24):
            stamp = start + timedelta(days=day, hours=hour)
            local_hour = (
                hour - 7
            ) % 24  # Pacific daylight time during this August scenario.
            sun = max(0.0, math.sin((local_hour - 5.5) * math.pi / 15))
            diurnal = math.cos((local_hour - 16) * math.pi / 12)
            for site, asset in enumerate(assets):
                zone, position = divmod(site, 6)
                exposure = (1 + math.sin(site * 2.481)) / 2
                air = (
                    21.5 + 0.63 * zone + 2.6 * exposure + warmth + front + 9.2 * diurnal
                )
                wind = max(
                    0.6,
                    5.2
                    - 2.5 * exposure
                    + 1.2 * math.cos(hour * 0.43 + site)
                    - front * 0.18,
                )
                solar = sun * (700 + 145 * exposure + 50 * math.sin(day * 0.51 + zone))
                # Site-dependent wetting and drainage, independent of electrical
                # loading. A lower valley's wet sites need not coincide with heat peaks.
                wetness = 15 + 3.3 * (math.sin(site * 0.9) + 1) + 8.7 * (position == 2)
                wetness += 3.1 * math.sin(day * 0.6 - zone * 0.23) + 4 * (
                    zone in {5, 7}
                )
                rain = max(0, 4 * math.sin(day * 0.6 - zone * 0.23) - 2.7)
                event = {
                    "asset_id": asset["asset_id"],
                    "timestamp": stamp.isoformat(),
                    "temperature_c": round(air, 2),
                    "wind_m_s": round(wind, 2),
                    "solar_w_m2": round(solar, 1),
                    "precip_mm_h": round(rain, 2),
                    "soil_moisture_pct": round(wetness - 0.55 * sun, 2),
                }
                (forward if lead > 0 else observed).append(event)
    return observed, forward


def demo_snapshot() -> Record:
    """Analyze thirty days of synthetic history and a seven-day weather scenario."""
    assets = _registry()
    observations, scenario = _weather(assets)
    result = analyze_assets(assets, observations, forecast_observations=scenario)
    result["forecast_method"] = "Synthetic weather scenario"
    return result
