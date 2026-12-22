# Operations dashboard

ClimaGrid gives a maintenance planner a geographic view of equipment exposure, the evidence behind each inspection priority, and a report to bring to a planning meeting. The interactive utility demonstration uses synthetic equipment, weather and inspection data. These data do not represent actual utility infrastructure or operational records.

![ClimaGrid operations dashboard showing the synthetic Cascade Electric territory, inspection queue and stress outlook](assets/operations-overview.png)

For a ten-minute arithmetic and file exchange exercise, open **Methodology → Verify the calculations**. The [independent evaluation guide](evaluation.md) explains how to replay the six synthetic cases in an empty register and compare them in a GIS.

## Start the dashboard

The pilot wheel contains the compiled interface, fonts and offline maps. On a trusted workstation with Python 3.10 or later, install the wheel supplied with this branch. From the directory containing the file, run the following commands in a terminal.

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install "./climagrid-0.3.0-py3-none-any.whl[operations]"
climagrid-dashboard --local-workspace
```

On Windows, activate the environment with `.venv\Scripts\activate`. Open [the local dashboard](http://127.0.0.1:3000/) in your browser. On subsequent visits, activate the environment and run `climagrid-dashboard --local-workspace`. Operators work entirely in the browser once the service is running.

The `report` extra adds direct PDF downloads on systems with WeasyPrint's native libraries. Install the wheel with `[operations,report]` to enable it. The base dashboard provides CSV exports and a printable standalone HTML brief.

### Run from source

Developers and pilot administrators can also use this branch directly. The frontend build requires Node.js 22.12+ and npm. Run these commands from the repository root in an activated Python environment.

```bash
npm ci --prefix web
npm run build --prefix web
python -m pip install -e ".[operations]"
climagrid-dashboard --local-workspace
```

`uv build` packages the compiled frontend into the wheel and source distribution. The release workflow runs the frontend build first. The Python API and the original `climagrid` CLI can be installed independently of the dashboard extra.

## Walk through a shift

1. **Explore the demonstration.** Open the map, choose a marker, and check the environmental input behind that asset's score. The place names in central Washington are real. The cooperative, assets, and weather are synthetic.
2. **Compare inspection candidates.** Open the inspection queue to review the leading exposures and their engineering basis. Check the magnitude, units, observation coverage, and asset class when choosing a site for review.
3. **Examine the outlook.** Review how exposure changes over the upcoming dates supplied by the workspace. Read its source and method alongside the chart.
4. **Record the crew decision.** Open an asset, update its inspection status, and record the basis for the decision. A completed inspection entry records the workflow decision. Its environmental inputs keep their original values.
5. **Prepare a handoff.** In **Reports**, choose priority equipment, scheduled inspections, or all assets. Download the printable brief or export CSV. Each entry includes its location, driving indicator, physical value, source, outlook peak, inspection status, planned date and field note.

## Bring an equipment register

To use a GIS export, select a WGS84 Point GeoJSON file and choose its stable ID property. Keep the same key in the weather file. **Reports → Export GeoJSON** returns a layer with daily scores, timing and coverage. It omits field notes. The [file contract](evaluation.md) describes supported fields, coordinate order and reconciliation checks.

Use an equipment CSV with a header row and one record per asset. Use a stable `asset_id` from the utility's inventory system and WGS84 decimal degrees. West longitudes are negative in the continental United States. The example below uses synthetic equipment data.

```text
asset_id,lat,lon,asset_type,name,area
DEMO-T01,47.43,-120.28,transformer,Training transformer,Valley
DEMO-L01,47.47,-120.25,distribution_line,Training span,Valley
```

| Column | Use |
| --- | --- |
| `asset_id` | Required unique identifier. Use the same spelling in the weather file. |
| `lat`, `lon` | Required coordinates in decimal degrees. |
| `asset_type` | Equipment class used to select applicable features. |
| `name`, `area` | Human-readable display name and service area. |
| `voltage_kv`, `install_year` | Optional inventory details. |

After importing equipment, add weather observations. The equipment file alone supplies location and identity. A useful exposure estimate also needs an applicable measured input. Keep the provider, units, and observation period with the source file.

## Map a pilot territory

The built-in map uses local raster assets for central Washington terrain and a generalized worldwide reference layer. A numbered marker groups nearby sites at the current zoom. Its color represents the highest exposure in that group. Select the marker to choose a site, or use the searchable asset register.

For detailed mapping in another territory, a GIS administrator can export a raster MBTiles basemap in Web Mercator (EPSG:3857) and launch the trusted workstation with it.

```bash
climagrid-dashboard --local-workspace --basemap /path/to/territory.mbtiles
```

ClimaGrid reads PNG, JPEG or WebP tiles from the archive. The utility map starts with this layer enabled. Choose **Map layers** to switch it off. Respect the map provider's attribution and offline-use terms when preparing the archive.

## Load public weather

After importing a register, choose **Load public weather** in **Asset inventory**. Choose a service area and the last UTC date of a seven-day period. The server requests hourly reanalysis through ClimaGrid’s existing NASA POWER adapter. Each request sends one location and the date range to NASA. Map navigation, demo exploration and CSV analysis use local data.

The refresh saves one site at a time and shows progress. Stopping the refresh preserves completed sites. On a provider error, the dashboard identifies the affected site and keeps previously committed data. Repeating the request updates matching hours. Uploaded measurements take precedence over NASA values for the same field, site and hour. An individual asset record also offers **Public weather**.

Temperature, wind, hourly precipitation and average shortwave irradiance can support heat, line heating and icing screening. Soil measurements can be supplied by CSV. Gridded reanalysis can be shared by nearby sites. Data publication lags observation time, so check the last available day and hourly coverage.

## Bring hourly weather

Use one row per asset and observation hour. Match the asset ID to an imported asset. Give each timestamp an explicit time zone, for example `2025-07-15T19:00:00Z`. Supply at least one supported measurement. The following records illustrate the format.

```text
asset_id,timestamp,temperature_c,wind_m_s,solar_w_m2,precip_mm_h,soil_moisture_pct
DEMO-T01,2025-07-15T19:00:00Z,35.8,3.2,695,0,21.8
DEMO-L01,2025-07-15T19:00:00Z,34.9,2.4,710,0,
```

| Measurement | Units |
| --- | --- |
| `temperature_c` | Ambient air temperature in °C |
| `wind_m_s` | Wind speed in metres per second |
| `solar_w_m2` | Solar irradiance in watts per square metre |
| `precip_mm_h` | Precipitation rate in millimetres per hour |
| `soil_moisture_pct` | Volumetric soil moisture in percent (enter 21.8 for 21.8%) |

A blank cell represents a missing observation. A measured zero, such as a dry-hour precipitation rate, has a different meaning. Save spreadsheets as UTF-8 CSV and verify units before importing. Each file is validated as a whole before any row is saved. A repeated asset ID updates an existing equipment record. A repeated asset-and-hour key across uploads updates the stored observation. Duplicate keys within a single file need correction.

The pilot accepts up to 1,000 assets, 50,000 observation rows and 50,000 forecast rows per workspace, with a 2 MiB limit on any one upload. For example, one week of hourly observations for 100 assets uses 16,800 rows. Larger analyses can use the existing [Python pipeline](getting_started.md).

## Read a score

The current score describes the latest UTC day with observations anywhere in the workspace. Each asset receives the highest of its available indicators, scaled to 0–100 and rounded to the nearest integer. A score of 70 or higher is **high**, 40–69 is **elevated**, and 0–39 is **low**. These thresholds are pilot screening rules. The fleet average weights each scored asset equally.

| Indicator | What contributes to the daily score |
| --- | --- |
| Heat exposure | Fraction of 24 hourly ambient temperatures above 35 °C. All 24 hours must be present. |
| Soil moisture | Peak supplied volumetric soil moisture scaled from 12% (0) to 40% (100), clipped at both ends. Site-specific soil properties can change its physical interpretation. |
| Line heating | Peak weather-only heating proxy for overhead lines. Each contributing sample needs temperature, wind, and solar irradiance. |
| Icing conditions | Peak weather heuristic for overhead lines. Each contributing sample needs temperature, precipitation, and wind. |

For example, the training transformer's 21.8% moisture reading yields a score of 35. Its one temperature reading cannot establish a daily heat-exposure fraction. The training span can also be screened for conductor and ice exposure. The accepted overhead line classes are `distribution_line`, `transmission_line`, and `overhead_line`.

Transformer records also display an Arrhenius aging sensitivity factor when temperature is available. It uses the engine's assumed 25 °C hotspot rise and a 110 °C reference. This factor is reported separately in its native units. The fleet-relative percentile in the asset record comes from ClimaGrid's original inspection report ranking.

The asset record shows usable hours for each indicator. For a peak-based leading indicator, expand **Peak inputs** to see the concurrent readings and sources at the earliest maximum. Use this time when comparing the result with an hourly weather file. A full-day heat count has no single peak hour. In GIS output, `sample_hours` counts observations and `driver_hours` counts usable hours for the leading indicator. A peak can rest on one usable hour even with 24 rows. Check the contributing sources and review [the equations and assumptions](engineering_audit.md) before comparing sites.

Missing features are omitted. An asset without an applicable feature on the workspace's latest UTC day has unknown exposure. Older observations still contribute to history. A low score with limited coverage deserves a different interpretation from a low score backed by a complete day's weather. Conductor and ice indices screen environmental conditions. Actual sag, clearance, and design ice loads require equipment and loading data beyond those indices.

## Interpret the outlook

The Cascade Electric demonstration has 30 days of synthetic hourly history through **August 18, 2025**, followed by a seven-day forward weather scenario. The dates stay fixed so demonstrations can be replayed.

The utility workspace starts with ClimaGrid's seven-day **persistence baseline**. Each scored asset carries its latest daily score forward. The first day is the next UTC date after the observation period. The outlook may therefore describe historical dates when replaying an old dataset.

Choose **Import forecast** on the forecast page to use a utility weather forecast. Use the hourly weather CSV schema with forecast values for dates one to seven UTC days after the latest observation day. Each import replaces the previous forecast in full. Only supplied sites and forecast dates contribute to that outlook. A newer observation day expires the imported outlook and restores persistence until a new forecast is supplied. Neither method supplies calibrated prediction intervals.

The Python [forecasting module](forecasting.md) supports separately trained, backtested quantile models. Its reported validation results apply to the target, assets, and test periods in that study.

Engineering review should combine the output with loading, inspection history, criticality, and local procedures before assigning work. An outage or remaining-life estimate would require asset-specific calibration and field validation. The underlying research and its limits are described in the [validation notes](validation_notes.md).

## Pilot storage and access

The service runs on the local computer by default. It stores inventory, weather, and inspection updates in SQLite. Use `--data-dir` to choose a directory in a backed-up location with access restricted to the utility operator. On Linux the default directory is `~/.local/share/climagrid/operations`, or `$XDG_DATA_HOME/climagrid/operations` when configured. Stop the service before copying the complete data directory for a backup, or use SQLite's online backup facility.

With **`--local-workspace`**, a trusted local installation opens the same saved register across browser profiles and service restarts. Restore the complete data directory and relaunch in this mode to recover work on another trusted machine. This mode only accepts loopback connections at `127.0.0.1` or `localhost`.

Without this flag, a browser cookie identifies an isolated workspace. This mode suits demonstrations where each visitor explores independently. Return in the same browser profile at the same host to resume. Clearing site data or ending a private-browsing session can remove access to that browser's previous imports.

Both modes keep demo and utility records separate. Inspection changes are timestamped. The asset drawer displays its five most recent entries. Concurrent changes to a record prompt the operator to reload before saving.

Keep exported reports and the database under the same access controls as the source asset register. A shared institutional installation needs an authenticated gateway, TLS, retention and recovery procedures, and a decision about which staff may view or edit a workspace. Engineering review and work-order authorization remain the utility’s responsibility.

## Verify a development build

```bash
python -m pip install -e ".[dev,operations]"
pytest tests/ -m "not integration"
cd web
npm ci
npx playwright install chromium
npm run test:e2e
```

The Playwright suite builds the application, starts it with a disposable SQLite directory, exercises the crew workflow and checks the desktop, tablet and phone layouts. Set `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` to use an existing Chromium installation.

### Reading an outlook

Choose a UTC calendar day under **Stress forecast**. Opening a row shows that day's
method, score and driver first. Missing values remain unavailable. The separate
observation section contains the latest site timestamp, current observation-day
score, measured inputs, coverage and review guidance. A site last seen before the
workspace observation day can have an unknown current score. Opening from inventory,
the map or inspections starts with observations. Inspection edits never change
weather evidence.

### Local forecast archive and recovery

Stop the service before upgrading. Back up the whole private data directory
(including SQLite WAL files) with restricted permissions. The first launch
creates missing tables and indexes in a single transaction. To roll back, stop
the service, move the upgraded directory aside, restore the complete pre-upgrade
copy to a clean directory, and start the prior code and matching web build.
Later decisions will remain only in the upgraded copy. Never overlay a backup
onto a live database.

The [gridpoint FAQ](https://weather-gov.github.io/api/gridpoints) defines
ISO 8601 supports and nullable values. The local archive keeps canonical JSON,
issue time when known, first receipt, parser revision and original intervals.
Only windGust and windSpeed are normalized (km/h divided by 3.6, or m/s).
They stay separate from the daily exposure engine. Conflicting overlaps are
quarantined. A peak spanning a window edge is shown as possible, with its
timing unresolved. Exact coverage is the union of fully supported intervals.
The archive retains eight recent versions per cell, every version pinned by
a saved review and 64 checks per target. Keep disk space available for retained
reviews. Reset and expiry cascade through workspace-owned records.

### Opt-in NWS retrieval

Run one loopback process with `climagrid-dashboard --local-workspace` and open
**My utility → 72-hour review**. Only use distribution_line, overhead_line or
overhead_distribution_line for confirmed overhead distribution assets in this
workflow. Other classes are excluded. Check the coordinates, then approve them
before Refresh now or Enable schedule. Importing different locations requires
new consent. Disable schedule stops future checks. Reload saved data is offline.
The public and browser-isolated servers do not register these routes.

The [NWS API](https://www.weather.gov/documentation/services-web-api) receives
latitude and longitude rounded to four decimal places on point lookups, and
office and grid indices on cell checks, plus normal HTTP headers, a project
User-Agent and available cache validators. Network peers also see connection
metadata. No asset keys or notes are sent. The client validates the HTTPS
grid link, refuses redirects, rechecks mappings after seven days and processes
one request at a time. Connect/read timeouts are 4/12 seconds. Up to two retries
use backoff and Retry-After. Long delays defer the provider. The service polls
the optional schedule each minute and reserves the next slot before fetching.
Use one workstation process per data directory.

The 72 elapsed hours start at decision time, independent of observations and
uploaded scenarios. A successful check does not reset the source age. Late
older issues cannot displace a newer covered forecast. Missing issue times
leave age unknown. Unavailable, stale and last-good values require manual
review. Set a local age limit before enabling watches. No default threshold is
supplied. This is inspection planning support only.

### Frozen gust reviews

On the workstation, refresh once for levels and again after the forecast
changes for differences. Choose a zone, elapsed window, area and capacity, then
**Save review**. A custom interval can start on the next whole UTC hour to
avoid clipping hourly peaks. This can leave less than 72 hours available.
Time arithmetic is in UTC even when the local offset changes. A review is a
snapshot. Reload saved reviews to see newer automatic snapshots.

The map, list, evidence drawer and printable HTML use one review ID. Keep the
brief private. Full comparable support is required for a change from the
preceding distinct cell version. A clipped maximum may belong outside the
window. Partial lines keep their known and possible peaks in manual review.
Among complete, available runs with known issue time, descending peak m/s
sets the order. With an age policy stale sources are withheld. Equal peaks
remain tied and text IDs allocate the remaining places. An explicit inclusion
with a reason consumes capacity first. No work is dispatched.

The optional rule covers one area and one rolling elapsed interval per
workstation. Set an age limit, choose a comparison and enter a utility-approved
gust threshold. Saving replaces the running rule and starts local evaluation
on refresh. Disable it from the same panel. A change of rule starts a separate
episode history. Unknown inputs cannot clear an episode. Confirmed clearance
or expiry closes it. Inspect the affected IDs together because sites sharing
a cell do not supply independent weather estimates. No email is sent.

### Recording findings and comparing fixed lists

Before saving a review, enter the utility list in rank order, one exact text
key per line, plus the follow-up hours. Both lists, capacity, tie rule,
overrides, eligibility, decision and cutoff are immutable. Open that review
to record visits or append corrections. Status in the daily inspection queue
is independent. Even a completed task has unknown findings until verified.
Under actionability/1 use confirmed actionable for a field-confirmed condition
requiring action under the agreed rubric, and no actionable finding for a
conclusive negative. Inaccessible, inconclusive, skipped and pending remain
unknown. The source, category, time, minutes and optional note are local.

The first conclusive visit in [decision, cutoff) after supersession counts
once per site per list. Evidence available later can change the follow-up
report, never the order or brief. Each list of size n shows [F/n, (F+U)/n]
with F confirmed and U unknown, and flags underfill below K. A difference
is shown only for two nonempty fully verified lists. Review the union and
outside checks separately. These data alone cannot estimate a territory-wide
miss rate. **Frozen lists and GIS check** reconciles an exported point copy
using exact text asset_id. It never imports notes or changes geometry. No
vendor compatibility certification is implied.

For prespecified studies the local POST /api/reviews design object also accepts
probabilities (a map from every eligible ID to its nonzero inclusion probability),
sampled (the realized ID list) for independent Bernoulli sampling, or feeders
(a map covering every eligible ID) for a complete paired census. Freeze these
before visits. With complete sampled response, the Horvitz–Thompson estimate
sums 1/p over sampled positives in the list and divides by actual list size.
Its design variance estimate sums (1-p)/p² over those positives and divides
by n². A sparse sample can produce unstable estimates, even above one. Missing
responses suppress weighting. For complete paired lists with at least ten
independent feeders overall and five in each list, the exploratory 95% interval
uses 2,000 paired feeder bootstrap resamples. Establish independence externally
before providing feeders. Otherwise use descriptive counts and bounds.
