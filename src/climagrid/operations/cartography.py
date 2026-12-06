"""Read an administrator-provided raster MBTiles basemap on a trusted workstation."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from html import unescape
from pathlib import Path
from re import sub

_MEDIA = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


class RasterBasemap:
    def __init__(self, path: Path):
        self.uri = path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(self.uri, uri=True)) as db:
            metadata = dict(db.execute("SELECT name,value FROM metadata"))
            # Use the actual archive's zoom range, including archives without
            # optional minzoom/maxzoom metadata. tiles may be an MBTiles view.
            low, high = db.execute(
                "SELECT min(zoom_level),max(zoom_level) FROM tiles"
            ).fetchone()
        self.media = _MEDIA.get(metadata.get("format", "").lower())
        if not self.media or low is None or not 0 <= low <= high <= 24:
            raise ValueError(
                "Use a nonempty EPSG:3857 raster MBTiles archive in PNG, JPEG or WebP format."
            )
        self.min_zoom = int(low)
        self.max_zoom = int(high)
        self.info = {
            "name": metadata.get("name") or "Utility basemap",
            "credit": unescape(
                sub(r"<[^>]+>", "", metadata.get("attribution", ""))
            ).strip(),
            "min_zoom": self.min_zoom,
            "max_zoom": self.max_zoom,
        }

    def tile(self, z: int, x: int, y: int) -> bytes | None:
        if not self.min_zoom <= z <= self.max_zoom or not (
            0 <= x < 2**z and 0 <= y < 2**z
        ):
            return None
        # Leaflet requests XYZ rows from the north. MBTiles stores TMS rows
        # counted from the south. The archive remains read-only.
        with closing(sqlite3.connect(self.uri, uri=True)) as db:
            row = db.execute(
                "SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=?",
                (z, x, 2**z - 1 - y),
            ).fetchone()
        return bytes(row[0]) if row else None
