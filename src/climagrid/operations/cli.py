"""Launch the browser dashboard from a source checkout or built wheel."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import click


@click.command()
@click.option(
    "--host", default="127.0.0.1", show_default=True, help="Address to listen on."
)
@click.option("--port", default=3000, show_default=True, type=click.IntRange(1, 65535))
@click.option(
    "--data-dir",
    type=click.Path(path_type=Path, file_okay=False),
    help="Directory for workspace data.",
)
@click.option(
    "--local-workspace",
    is_flag=True,
    help="Keep one persistent register across browsers on a trusted local workstation.",
)
@click.option(
    "--basemap",
    type=click.Path(path_type=Path, exists=True, dir_okay=False, readable=True),
    help="Raster MBTiles archive for a local utility workspace.",
)
def main(
    host: str,
    port: int,
    data_dir: Path | None,
    local_workspace: bool,
    basemap: Path | None,
) -> None:
    """Serve the ClimaGrid operations workspace."""
    try:
        import uvicorn

        from .server import create_app
    except ModuleNotFoundError as exc:
        raise click.ClickException(
            'Install the dashboard dependencies with pip install "climagrid[operations]".'
        ) from exc
    if local_workspace and host not in {"localhost", "127.0.0.1"}:
        raise click.ClickException(
            "--local-workspace requires --host 127.0.0.1 or localhost. Use browser-isolated mode for a hosted demo."
        )
    if data_dir is None:
        data_dir = (
            Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
            / "climagrid"
            / "operations"
        )
    try:
        app = create_app(
            data_dir, local_workspace=local_workspace, basemap_path=basemap
        )
    except (ValueError, sqlite3.DatabaseError) as exc:
        raise click.ClickException(str(exc)) from exc
    uvicorn.run(app, host=host, port=port, access_log=False)


if __name__ == "__main__":
    main()
