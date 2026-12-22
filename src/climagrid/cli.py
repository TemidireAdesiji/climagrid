"""
Command-line interface for climagrid.

Usage examples
--------------
  climagrid fetch --assets assets.csv --start 2024-07-01 --end 2024-07-08
  climagrid fetch --assets assets.csv --start 2024-07-01 --end 2024-07-08 \\
      --sources nasa_power,usfs_wfigs --output features.parquet
  climagrid schema
"""

from __future__ import annotations

import sys
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

import click


@click.group()
@click.version_option(package_name="climagrid")
def main() -> None:
    """climagrid: climate data, grid-ready.

    Fetch NOAA/NASA/USDA/USFS environmental data and compute
    predictive-maintenance stress features for utility assets.
    """


@main.command()
@click.option(
    "--assets", "-a",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="Asset CSV or GeoJSON file (must have asset_id, lat, lon columns).",
)
@click.option(
    "--start", "-s",
    required=True,
    metavar="YYYY-MM-DD",
    help="Start date (UTC).",
)
@click.option(
    "--end", "-e",
    required=True,
    metavar="YYYY-MM-DD",
    help="End date (UTC, inclusive).",
)
@click.option(
    "--sources",
    default="nasa_power",
    show_default=True,
    help="Comma-separated data source names. "
         "Valid: nasa_power, noaa_hrrr, noaa_ncei, usda_nrcs, usfs_wfigs.",
)
@click.option(
    "--features",
    default="all",
    show_default=True,
    help="Comma-separated feature names or 'all'. "
         "Valid: thermal, conductor_sag, freeze_thaw, ice_loading, soil, wildfire.",
)
@click.option(
    "--output", "-o",
    default="climagrid_output.parquet",
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output file path (.parquet or .csv).",
)
@click.option(
    "--long-form",
    is_flag=True,
    default=False,
    help="Write long-form Parquet (feature_name, feature_value rows) instead of wide.",
)
@click.option(
    "--bbox-radius",
    default=50.0,
    show_default=True,
    metavar="KM",
    help="Margin around the asset extent in kilometres.",
)
def fetch(
    assets: Path,
    start: str,
    end: str,
    sources: str,
    features: str,
    output: Path,
    long_form: bool,
    bbox_radius: float,
) -> None:
    """Fetch environmental data and compute stress features for utility assets."""
    import climagrid
    from climagrid.outputs import to_csv, to_long_parquet, to_parquet

    try:
        start_dt = datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        end_dt = datetime.combine(datetime.strptime(end, "%Y-%m-%d"), time.max, timezone.utc)
        if end_dt < start_dt:
            raise ValueError("End date must be on or after the start date.")
    except ValueError as exc:
        raise click.BadParameter(str(exc), param_hint="--start/--end") from exc

    source_list = [s.strip() for s in sources.split(",") if s.strip()]
    feature_list: list[str] | str = (
        "all"
        if features.strip().lower() == "all"
        else [f.strip() for f in features.split(",") if f.strip()]
    )

    click.echo(f"Assets:   {assets}")
    click.echo(f"Period:   {start} → {end}")
    click.echo(f"Sources:  {', '.join(source_list)}")
    click.echo(f"Features: {features}")

    try:
        df = climagrid.run(
            assets,
            start_dt=start_dt,
            end_dt=end_dt,
            sources=source_list,
            features=feature_list,
            bbox_radius_km=bbox_radius,
        )
    except Exception as exc:
        click.secho(f"Error: {exc}", fg="red", err=True)
        sys.exit(1)

    if df.empty:
        raise click.ClickException("No observations returned. Check source availability.")

    suffix = output.suffix.lower()
    if long_form and suffix == ".parquet":
        out_path = to_long_parquet(df, output)
        fmt = "long-form Parquet"
    elif suffix == ".csv":
        out_path = to_csv(df, output)
        fmt = "CSV"
    else:
        out_path = to_parquet(df, output)
        fmt = "Parquet"

    click.secho(
        f"✓ {len(df):,} rows × {df.shape[1]} columns → {out_path} ({fmt})",
        fg="green",
    )


@main.command()
@click.option(
    "--assets", "-a",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="Asset CSV or GeoJSON file (must have asset_id, lat, lon columns).",
)
@click.option("--start", "-s", required=True, metavar="YYYY-MM-DD", help="Start date (UTC).")
@click.option("--end", "-e", required=True, metavar="YYYY-MM-DD", help="End date (UTC, inclusive).")
@click.option(
    "--sources", default="nasa_power", show_default=True,
    help="Comma-separated data source names.",
)
@click.option(
    "--features", default="all", show_default=True,
    help="Comma-separated feature names or 'all'.",
)
@click.option(
    "--output", "-o",
    default="climagrid_report.pdf",
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output PDF path. A companion inspection-list CSV is written alongside it.",
)
@click.option(
    "--top-n", default=20, type=click.IntRange(min=1), show_default=True,
    help="Number of highest-priority assets to list in the PDF.",
)
@click.option("--title", default=None, help="Report title (optional).")
@click.option("--bbox-radius", default=50.0, show_default=True, metavar="KM")
def report(
    assets: Path,
    start: str,
    end: str,
    sources: str,
    features: str,
    output: Path,
    top_n: int,
    title: str | None,
    bbox_radius: float,
) -> None:
    """Generate a co-op-ready PDF inspection report (priority list and map)."""
    import climagrid
    from climagrid.outputs import generate_report, rank_assets

    try:
        start_dt = datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        end_dt = datetime.combine(datetime.strptime(end, "%Y-%m-%d"), time.max, timezone.utc)
        if end_dt < start_dt:
            raise ValueError("End date must be on or after the start date.")
    except ValueError as exc:
        raise click.BadParameter(str(exc), param_hint="--start/--end") from exc

    source_list = [s.strip() for s in sources.split(",") if s.strip()]
    feature_list: list[str] | str = (
        "all"
        if features.strip().lower() == "all"
        else [f.strip() for f in features.split(",") if f.strip()]
    )

    click.echo(f"Assets:  {assets}")
    click.echo(f"Period:  {start} to {end}")

    try:
        df = climagrid.run(
            assets, start_dt=start_dt, end_dt=end_dt,
            sources=source_list, features=feature_list, bbox_radius_km=bbox_radius,
        )
    except Exception as exc:
        click.secho(f"Error: {exc}", fg="red", err=True)
        sys.exit(1)

    if df.empty:
        click.secho("Error: no data returned; cannot build a report.", fg="red", err=True)
        sys.exit(1)

    try:
        ranked = rank_assets(df)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc
    csv_path = output.with_name(output.stem + "_inspection_list.csv")
    from climagrid.operations.reports import _cell

    safe_table = ranked.copy()
    for field in ("asset_id", "asset_type"):
        if field in safe_table:
            safe_table[field] = safe_table[field].map(_cell)
    safe_table.to_csv(csv_path, index=False)

    try:
        pdf_path = generate_report(
            df, output,
            title=title or "climagrid asset stress report",
            top_n=top_n,
            period=f"{start} to {end}",
        )
    except ImportError as exc:
        click.secho(f"Error: {exc}", fg="red", err=True)
        click.secho(f"The inspection-list CSV was still written to {csv_path}.", fg="yellow")
        sys.exit(1)

    top = ranked.dropna(subset=["priority_score"]).head(min(top_n, 10))
    click.echo("\nHighest-priority assets:")
    for _, r in top.iterrows():
        click.echo(f"  {int(r['rank']):>3}. {str(r['asset_id']):<24} {r['dominant_hazard']}")
    click.secho(f"\n✓ PDF report:      {pdf_path}", fg="green")
    click.secho(f"✓ Inspection list: {csv_path}", fg="green")


@main.command()
@click.option(
    "--assets", "-a",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="Asset CSV or GeoJSON file (must have asset_id, lat, lon columns).",
)
@click.option(
    "--model-dir", "-m",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="Directory with manifest.json and saved models, or a single .joblib. "
         "Train these with the forecasting training notebook.",
)
@click.option(
    "--history-end", default=None, metavar="YYYY-MM-DD",
    help="End of the recent window to fetch (UTC). Default: previous UTC day.",
)
@click.option(
    "--output", "-o",
    default="climagrid_forecast.parquet",
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output file path (.parquet or .csv).",
)
def forecast(
    assets: Path,
    model_dir: Path,
    history_end: str | None,
    output: Path,
) -> None:
    """Forecast asset stress from saved models (load-and-serve; never trains)."""
    import climagrid

    try:
        end_dt = (
            datetime.strptime(history_end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            if history_end
            else datetime.now(timezone.utc) - timedelta(days=1)
        )
    except ValueError as exc:
        raise click.BadParameter(str(exc), param_hint="--history-end") from exc

    click.echo(f"Assets:  {assets}")
    click.echo(f"Models:  {model_dir}")
    click.echo(f"As of:   {end_dt.date()}")

    try:
        result = climagrid.forecast(assets, model_dir, history_end=end_dt)
    except ImportError as exc:
        click.secho(f"Error: {exc}", fg="red", err=True)
        sys.exit(1)
    except Exception as exc:
        click.secho(f"Error: {exc}", fg="red", err=True)
        sys.exit(1)

    if result.empty:
        click.secho(
            "No forecast available. Check the models and recent observations.",
            fg="yellow",
        )

    if result.empty:
        sys.exit(1)
    suffix = output.suffix.lower()
    if suffix == ".csv":
        result.to_csv(output, index=False)
        fmt = "CSV"
    else:
        result.to_parquet(output, index=False)
        fmt = "Parquet"

    click.secho(f"✓ {len(result):,} rows → {output} ({fmt})", fg="green")


@main.command()
@click.option(
    "--output", "-o",
    default=None,
    type=click.Path(path_type=Path),
    help="Optional path to write schema JSON file.",
)
def schema(output: Path | None) -> None:
    """Print the climagrid column schema."""
    import climagrid

    summary = climagrid.schema_summary()
    click.echo(summary.to_string(index=False))

    if output:
        from climagrid.outputs import to_json_schema
        to_json_schema(output)
        click.secho(f"✓ Schema written to {output}", fg="green")


@main.command()
@click.option("--assets", "-a", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path), help="Equipment CSV or WGS84 point GeoJSON.")
@click.option("--weather", "-w", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path), help="Hourly observations CSV with explicit UTC offsets.")
@click.option("--id-field", default="asset_id", show_default=True, help="Stable ID property in GeoJSON.")
@click.option("--output", "-o", required=True, type=click.Path(dir_okay=False, path_type=Path), help="New .geojson layer or detailed .json result.")
def screen(assets: Path, weather: Path, id_field: str, output: Path) -> None:
    """Reproduce daily dashboard exposure from local files without network access."""
    import json

    from climagrid.exchange import exposure_geojson
    from climagrid.exchange import screen as screen_files

    if output.suffix.lower() not in {".geojson", ".json"}:
        raise click.BadParameter("Choose .geojson or .json", param_hint="--output")
    try:
        result = screen_files(assets, weather, id_field=id_field)
        content = exposure_geojson(result) if output.suffix.lower() == ".geojson" else json.dumps(result, allow_nan=False, indent=2)
        with output.open("x", encoding="utf-8") as stream:
            stream.write(content)
    except (ValueError, OSError) as exc:
        raise click.ClickException(str(exc)) from exc
    scored = sum(asset["score"] is not None for asset in result["assets"])
    click.echo(f"{result['policy']} · {scored} of {len(result['assets'])} scored · {output}")


@main.command("corridors")
@click.option("--lines",required=True,type=click.Path(exists=True,dir_okay=False,path_type=Path))
@click.option("--study",required=True,type=click.Path(exists=True,dir_okay=False,path_type=Path))
@click.option("--id-field",default="asset_id",show_default=True)
@click.option("--output",required=True,type=click.Path(dir_okay=False,path_type=Path))
def corridor_study(lines:Path,study:Path,id_field:str,output:Path) -> None:
    """Run an opt-in offline storm comparison on WGS84 LineStrings."""
    import json

    from climagrid.corridors import corridors
    from climagrid.operations.imports import MAX_FILE_BYTES
    from climagrid.study import compare

    try:
        with lines.open("rb") as stream:
            selections=corridors(stream.read(MAX_FILE_BYTES+1),id_field)
        design=json.loads(study.read_text(encoding="utf-8-sig"))
        result=json.dumps(compare(selections,design),indent=2,allow_nan=False,sort_keys=True)
        with output.open("x",encoding="utf-8") as dst:
            dst.write(result)
    except (ValueError,OSError,KeyError,TypeError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Offline research only · {len(selections)} corridors · {output}")
