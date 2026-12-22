# climagrid

**Climate data, grid-ready.**

ClimaGrid is an open-source dashboard and Python toolkit for screening weather exposure at electric utility assets. It combines public or locally supplied observations with an equipment register.

Utility engineers and maintenance planners can work in the browser with the [Operations dashboard](operations.md). Start with the sample cooperative or bring an equipment register and local weather observations.

```{code-block} python
import climagrid
from datetime import datetime, timezone

df = climagrid.run(
    "my_coop_assets.csv",
    start_dt=datetime(2024, 7, 1, tzinfo=timezone.utc),
    end_dt=datetime(2024, 7, 8, tzinfo=timezone.utc),
    sources=["nasa_power"],
    features="all",
)
# → DataFrame: asset_id, timestamp, nasa_temperature_2m, ...,
#              feat_thermal_aging_factor, feat_conductor_sag_index, ...
```

---

## Why climagrid?

Small utilities can review the inputs behind inspection candidates, use the results alongside an existing GIS and evaluate the method using synthetic equipment data. Start with the [independent evaluation](evaluation.md). The [engineering audit](engineering_audit.md) distinguishes weather indicators from design calculations and explains how missing data affects the results.

---

## Contents

```{toctree}
:maxdepth: 2
:caption: User Guide

getting_started
operations
corridors
public_demo
evaluation
engineering_audit
data_sources
schema
forecasting
```

```{toctree}
:maxdepth: 2
:caption: Context

related_work
national_impact
validation_notes
```

```{toctree}
:maxdepth: 2
:caption: API Reference

api/index
```

---

## License

Apache 2.0: free for commercial and research use, patent grants included.
See [LICENSE](https://github.com/TemidireAdesiji/climagrid/blob/main/LICENSE).
