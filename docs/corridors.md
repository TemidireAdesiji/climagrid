# Offline corridor research

This opt-in command writes a new JSON result. It never imports a feeder into
the point inventory, changes the daily indicators or changes production order.
Use local authorized extracts. A synthetic example runs from the repository root.

```bash
python examples/corridor_study.py study-example
climagrid corridors --lines study-example/lines.geojson --study study-example/study.json --output study-example/result.json
```

The fixture contains two lines and no verified outcomes. Both have gust and
moisture support. One loses canopy coverage. The resulting undercoverage,
ordering and ties can be examined. No improvement in field yield, structural
loading or outage prediction can be established. Roll back by retiring the
research output. This extension has no migration or scheduled download.

## Geometry and assignment

Use an RFC 7946 FeatureCollection of at most 1,000 explicit LineStrings,
2 MiB maximum. Supply a unique text asset_id (or --id-field), WGS84 longitude
then latitude. Check axis order upstream when both numbers are plausible as
latitudes. Multipart and dateline crossings require explicit segmentation.
Every output stores original geometry and its content revision. WGS84 geodesic
lengths are in metres. Never join unrelated point sites to infer a feeder.

Use documented cell rectangles [west, south, east, north] and gust maxima in
m/s for the same interval. Intersection lengths weight the spatial mean of
these maxima. The peak, contributing cell and distinct available estimates
are separate. Unknown sections or overlapping support withhold the mean.
Use local, non-retracing distribution lines and genuinely rectangular bounds.
Do not substitute bounding envelopes for irregular cell footprints.

For point-only research the Python function
`climagrid.corridors.assignment(line, gusts, spacing=500, lookup=lookup)`
accepts a **local** function of longitude and latitude returning a cell key
or None. It includes segment endpoints, intermediate geodesic samples and a
nested half-spacing pass. The reported spacing is an upper bound in metres.
The finer estimate uses trapezoidal distance weights, never a sum over cells.
Compare coarse_cells with cells, density_sensitive, gap and short_crossing.
Narrow gaps or crossings can remain undetected. Approximate sampling stays
outside the CLI comparison.

## Inputs and assumptions

Use the generator as a machine-readable example. Each case fixes one storm,
region, decision time, storm interval, follow-up cutoff and eligible class
(overhead distribution lines). Use timestamps with offsets. Each vintage needs
version, observed (effective time) and available (when known locally). Keep
the last effective vintage actually available by the decision. The baseline
contains utility_rank (ascending), score (existing daily indicator) and
wind_speed (m/s). Archive the exact weather interval, bounds and gusts.
Separate authorized local field visits use asset_id, visited and a nullable
actionable flag. Use only conclusive outcomes under a common rubric.

* [NLCD tree canopy](https://www.mrlc.gov/data/nlcd-tree-canopy-cover-conus-55)
  uses a locally clipped, north-up pixel matrix, projected metre CRS, upper-left
  outer origin, resolution_m, year and source. Convert no-data codes to null.
  Supply a justified width_m **on each side** and rationale. Intersect pixels
  with a local equal-area buffer at half, nominal and double width. The mean
  weights only valid intersected area. Missing area, including outside the
  extract, reduces valid_fraction. The exploratory comparison requires 90%
  coverage. Canopy cannot establish reach, fall risk, clearance or leaf state.
* Wetness prefers approved local observations, then approved
  [SMAP L4](https://nsidc.org/data/spl4smau). Keep series ID, depth interval
  in cm, support, unit and version consistent. A midrank percentile requires
  30 distinct prior UTC dates using the last available reading per day,
  excluding the current day. This minimum limits discreteness, and does
  not establish a seasonal climatology. Check age and reference dates.
* Keep [USGS elevation](https://www.usgs.gov/3d-elevation-program), slope,
  aspect and separately observed leaf state with their own source, timing
  and spatial support. Downslope winds and wet snow need dedicated observations.

The study fixes a chronological split, holds whole storms together, and
withholds named regions from training. These prespecified, transparent
orders require no model fitting. Compare utility, daily score, simple wind
speed and spatially averaged gust. Then add wetness, canopy and observed
seasonal leaf state as **successive tie-breakers** (higher first, leaf-on
before leaf-off), finally text ID. This tests availability and tie sensitivity
only. Each method reports field loss, actual selection, underfill, descriptive
yield bounds and selection on the common complete population. Hold K, class,
decision and opportunity for follow-up fixed. Missing visits remain unknown.
Independent evidence of prespecified partner benefit is required before any
operational change.
