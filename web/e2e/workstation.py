"""Disposable workstation with a fixed clock and a synthetic NWS transport."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from tests.test_operations.grid_fixture import T, point, wind

from climagrid.operations import server
from climagrid.operations.provider import Provider
from climagrid.operations.store import WorkspaceStore


def fixture(store):
    versions = iter([64.8, 82.8])

    def get(url, **kwargs):
        if "/points/" in url:
            return point(2 if "42.0000" in url else 1)
        import json

        result = wind()
        payload = result.json()
        v = None if "2,2" in url else next(versions, 82.8)
        for row in payload["properties"]["windGust"]["values"]:
            row["value"] = v
        result._content = json.dumps(payload).encode()
        return result

    return Provider(store, lambda: T, get)


with TemporaryDirectory() as directory:
    path = Path(directory)
    store = WorkspaceStore(path)
    store.import_records(
        store.local_session(),
        [
            dict(
                asset_id=f"000{i + 1}",
                name=f"Span {i + 1}",
                lat=40 + i,
                lon=-120,
                asset_type="distribution_line",
                area="North",
            )
            for i in range(3)
        ],
        kind="assets",
    )
    server.Provider = fixture
    uvicorn.run(
        server.create_app(path, local_workspace=True),
        host="127.0.0.1",
        port=int(os.environ["CLIMAGRID_E2E_PORT"]) + 1,
        access_log=False,
    )
