<p align="center">
  <img src="https://raw.githubusercontent.com/TemidireAdesiji/climagrid/main/docs/assets/banner.png" alt="climagrid" />
</p>

<h1 align="center">climagrid</h1>

<p align="center">
  <strong>Use weather data to prioritize inspections of power lines and transformers.</strong><br>
  ClimaGrid is an open-source dashboard and Python toolkit for electric cooperatives, municipal utilities and grid researchers.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache%202.0-blue.svg" alt="License: Apache 2.0" /></a>
  <a href="https://pypi.org/project/climagrid/"><img src="https://img.shields.io/pypi/v/climagrid?logo=pypi&logoColor=white&cacheSeconds=1" alt="PyPI" /></a>
  <a href="https://github.com/TemidireAdesiji/climagrid/actions/workflows/ci.yml"><img src="https://github.com/TemidireAdesiji/climagrid/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://climagrid.readthedocs.io/en/latest/"><img src="https://readthedocs.org/projects/climagrid/badge/?version=latest" alt="Docs" /></a>
  <img src="https://img.shields.io/badge/python-3.10+-3776ab?logo=python&logoColor=white" alt="Python 3.10+" />
  <a href="https://doi.org/10.5281/zenodo.20256535"><img src="https://img.shields.io/badge/DOI-10.5281%2Fzenodo.20256535-blue.svg" alt="DOI" /></a>
  <a href="https://codecov.io/github/TemidireAdesiji/climagrid"><img src="https://codecov.io/github/TemidireAdesiji/climagrid/graph/badge.svg?token=ACX1C8SW1Q" alt="Coverage" /></a>
</p>

---

[Try the synthetic demo](https://climagrid-demo.fly.dev/) · [Run locally](docs/operations.md#start-the-dashboard) · [Use Python](#quick-start) · [Verify the calculations](docs/evaluation.md)

## Why this matters for U.S. grid resilience

**High winds are forecast and a crew can inspect ten sites. Which ten should the planner put on the list?**

ClimaGrid’s [72-hour wind review](docs/operations.md#opt-in-nws-retrieval) matches National Weather Service forecasts to points on overhead distribution lines. The planner can rank sites by forecast gusts, check for gaps in coverage and save a shortlist alongside the utility’s usual inspection priorities.

The United States has [830 electric distribution cooperatives](https://www.electric.coop/electric-cooperative-fact-sheet) and [about 2,000 public power utilities](https://www.publicpower.org/our-members). The [U.S. Department of Energy](https://www.energy.gov/sites/default/files/2024-07/48726_DOE_OE_TDC_Distribution_Grid_Codes_Pathways_RELEASE_508.pdf#page=11) notes that smaller utilities may have fewer resources for advanced planning and analysis.

**ClimaGrid’s goal is to make weather-informed inspection planning practical for smaller utilities across the country.** A rural cooperative and a municipal utility can use the same open code and [pilot protocol](#evaluating-impact) without building separate weather data systems from scratch. They can compare aggregate findings per inspection across climates and seasons while keeping their equipment maps and field records private.

## Operations dashboard

[![ClimaGrid dashboard showing the synthetic Cascade Electric territory, ranked inspection priorities and stress outlook](docs/assets/operations-overview.png)](docs/operations.md)

[Try the offline demo](docs/operations.md#walk-through-a-shift) with 48 synthetic assets in central Washington, 30 days of hourly weather and a seven-day outlook. Select a site on the map to inspect the readings behind its score, check for missing hours and prepare a field brief. The demo contains no real utility records.

For a pilot, use the [local dashboard](docs/operations.md#start-the-dashboard) on an approved workstation. Import an equipment register and local measurements, or request NASA POWER weather history. The optional wind review requires local workspace mode. Online weather requests send location information to the provider. Use only synthetic data in a [public demo](docs/public_demo.md).

## Evaluate ClimaGrid

Exposure scores describe weather and environmental conditions at a site. They cannot tell you whether equipment is damaged or likely to fail. The utility retains responsibility for inspection and work decisions.

| Question | What you can check |
| --- | --- |
| Can I reproduce the calculations? | Open **Methodology → Verify the calculations**. The [evaluation kit](docs/evaluation.md) includes six synthetic cases with hand calculations, missing readings and IDs with leading zeros. Compare the results in your GIS or with `climagrid screen`. |
| What assumptions affect the scores? | The [engineering audit](docs/engineering_audit.md) documents the equations, data checks, corrections to earlier results and limits of each indicator. |
| How well does the optional Python model forecast exposure? | The [public weather benchmark](docs/validation_notes.md) compares a temperature-based indicator against two simple forecasts at three U.S. locations. It uses no equipment or outage records. |

Use the [source build](docs/operations.md#run-from-source) for the dashboard and evaluation workflows. See the [GIS exchange guide](docs/evaluation.md#how-to-work-alongside-existing-systems) for file transfers involving NISC, Esri and other systems. The PyPI badge and published documentation describe the released package.

## Python toolkit

The Python toolkit matches equipment locations to data from [five federal sources](#data-sources). It returns a DataFrame of [environmental stress features](#environmental-stress-features), with one row per asset and timestamp. Engineers can join these features to maintenance records. Researchers can use the same calculations to compare heat, freeze-thaw cycles and other exposures across regions.

The optional [forecasting module](docs/forecasting.md) estimates future daily feature values. Check the forecast dates and how often the reported intervals contain the observed values.

![climagrid pipeline](https://raw.githubusercontent.com/TemidireAdesiji/climagrid/main/docs/assets/pipeline.png)

---

## Quick start

Install the core package and PyArrow for Parquet export. The example below requests weather data from NASA POWER. Use public or synthetic coordinates unless your utility has approved sharing locations.

```bash
pip install climagrid pyarrow
```

```python
import climagrid
from datetime import datetime, timezone

df = climagrid.run(
    "my_transformers.csv",          # CSV with asset_id, lat, lon columns
    start_dt=datetime(2024, 7, 1,  tzinfo=timezone.utc),
    end_dt=datetime(2024, 7, 31, 23, tzinfo=timezone.utc),
    sources=["nasa_power"],         # no API key required
    features="all",
)
df.to_parquet("stress_features.parquet")
```

![climagrid terminal demo](https://raw.githubusercontent.com/TemidireAdesiji/climagrid/main/docs/assets/demo.gif)

Match rows to maintenance records by asset ID and time. See the [quickstart notebook](https://github.com/TemidireAdesiji/climagrid/blob/main/examples/quickstart.ipynb) for a worked example.

To generate a ranked PDF report and a CSV inspection list from the command line, install the report extra and the native libraries required by WeasyPrint.

```bash
pip install "climagrid[report]"
climagrid report --assets my_assets.csv --start 2024-07-01 --end 2024-07-31
```

The original report ranks each site by its highest within-feature percentile of period peaks. This relative rank depends on the comparison group. For the dashboard’s daily screening policy, use [`climagrid screen`](docs/evaluation.md#reproduce-with-the-sdk-or-cli). Both methods screen exposure and require separate evidence about actual equipment condition.

![Asset thermal stress map, 33 real substations across 7 U.S. states](https://raw.githubusercontent.com/TemidireAdesiji/climagrid/main/docs/assets/quickstart_map.png)

For the lower-level adapter API (fetching individual data sources, custom feature computation) see the [documentation](https://climagrid.readthedocs.io).

---

## Forecasting

The Python model estimates future environmental features. The operations dashboard provides a persistence baseline and can screen an uploaded weather outlook. These methods answer different questions.

```bash
pip install "climagrid[ml]"
```

```python
import climagrid

# Train models once (see the forecasting guide / training notebook), then serve:
forecast = climagrid.forecast(
    "my_assets.csv",   # asset_id, lat, lon
    "models/",         # saved models: a dir with manifest.json, or a single .joblib
)
# → per-asset, per-horizon p10 / p50 / p90 stress forecasts
```

The [public benchmark](docs/validation_notes.md#public-forecast-replay) tests one temperature-based indicator at three locations, one each in Washington, Texas and Minnesota. Averaged across four test periods in 2024, forecast skill was positive against both persistence and climatology at all seven horizons. In one period, carrying forward the latest value worked better one and two days ahead. At day seven, the model’s 80% interval contained 73.9% of observed values on average.

---

## Data sources

| Agency | Dataset | Variables | Frequency |
|---|---|---|---|
| NOAA | HRRR (3 km CONUS) | Temperature, wind, precipitation, humidity, solar | Hourly |
| NOAA | NCEI CDO (GHCND) | Temperature, wind, precipitation | Daily |
| NASA | POWER API (MERRA-2) | Surface meteorology, irradiance | Hourly |
| USDA NRCS | SCAN / SNOTEL | Soil moisture, soil temperature, snow water equivalent | Hourly |
| USFS / NIFC | WFIGS | Active wildfire perimeters, fire area | Daily |

All sources are free and publicly accessible. NOAA NCEI requires a free API token (register at ncdc.noaa.gov/cdo-web/token, then set the `NOAA_CDO_TOKEN` environment variable). All other sources work without credentials.

---

## Environmental stress features

| Feature | Output column | Example assets | Basis |
|---|---|---|---|
| Transformer aging sensitivity | `feat_thermal_aging_factor` | Transformers | Arrhenius model with assumed rise |
| Heat accumulation hours | `feat_heat_hours_above_35c` | Transformers, switchgear | Temperature threshold |
| Freeze-thaw cycles | `feat_freeze_thaw_cycles` | Conductors, insulators, poles | n/a |
| Icing conditions | `feat_ice_loading_risk` | Overhead T&D lines | Weather heuristic |
| Soil moisture proxy | `feat_soil_saturation_index` | Underground cables, poles | n/a |
| Wildfire proximity score | `feat_wildfire_proximity` | All overhead assets | n/a |
| Line heating proxy | `feat_conductor_sag_index` | Overhead T&D lines | Weather-only proxy |

---

## How this is different from existing tools

| Tool | What it does | How climagrid is different |
|---|---|---|
| atlite (PyPSA) | Turns weather into renewable-generation forecasts | ClimaGrid estimates weather exposure at equipment locations |
| ERAD (NREL) | Estimates damage from one-time disasters (hurricanes, floods) | ClimaGrid produces time series for routine maintenance planning |
| OpenSTEF | Forecasts feeder load using weather inputs | ClimaGrid estimates environmental stress indicators for individual assets |
| NRECA OMF | Simulates rural-coop feeders to evaluate new technologies | ClimaGrid supplies environmental inputs to maintenance models |
| EEweather (OpenDSM) | Pulls NOAA temperature for energy-efficiency baselines | ClimaGrid combines five federal sources to screen equipment exposure |

See the [full related-work review](https://github.com/TemidireAdesiji/climagrid/blob/main/docs/related_work.md).

---

## Evaluating impact

**Does a weather-informed shortlist lead to more confirmed problems per inspection than the utility’s usual approach?** A utility can test this during a [local pilot](docs/national_impact.md).

1. **Before inspections**, [save the utility’s list and the wind review list](docs/operations.md#recording-findings-and-comparing-fixed-lists) with the same number of inspection slots. Agree on what counts as a finding that requires action and when follow-up ends.
2. **During the trial**, record review time and field findings. Keep missed visits and inconclusive inspections separate from confirmed negative results. Check a sample of sites outside both lists.
3. **After follow-up**, report the total sites on each list, the number with confirmed problems and the number with unknown outcomes. Compare rates directly only when both lists are fully verified.

The experimental [line corridor study](docs/corridors.md) takes this comparison further. It tests how soil moisture, tree cover and seasonal leaf conditions break ties between lines with the same wind exposure. Researchers can set aside entire storms and regions to check whether findings hold elsewhere. The example uses two synthetic lines. The study leaves operational priorities unchanged.

[Current evidence](docs/validation_notes.md) does not establish fewer outages, cost savings or longer equipment life. For [technical feedback or pilot inquiries](docs/evaluation.md#technical-feedback-and-pilot-inquiries), please share only synthetic examples.

## Citation

For research, regulatory filings or utility planning, use the citation below or the metadata in [CITATION.cff](https://github.com/TemidireAdesiji/climagrid/blob/main/CITATION.cff).

```
Adesiji, T. (2026). climagrid: Open-source environmental stress feature toolkit
to support electric utility predictive maintenance (v0.3.0). Apache 2.0.
https://doi.org/10.5281/zenodo.20256535
```

---

## Contributing

ClimaGrid is an independent open-source project. Temidire Adesiji leads engineering and Tomiwa Adebayo leads utility partnerships and strategy. [Meet the team](https://climagrid.dev/)

ClimaGrid welcomes contributions from utility engineers, data scientists and researchers. See [CONTRIBUTING.md](https://github.com/TemidireAdesiji/climagrid/blob/main/CONTRIBUTING.md) for how to add a new data source adapter or stress feature. Project governance is documented in [GOVERNANCE.md](https://github.com/TemidireAdesiji/climagrid/blob/main/GOVERNANCE.md).

---

## License

Apache License 2.0. See [LICENSE](https://github.com/TemidireAdesiji/climagrid/blob/main/LICENSE) for full text.

Copyright 2026 Temidire Adesiji
