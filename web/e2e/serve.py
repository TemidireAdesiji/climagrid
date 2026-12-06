"""Run the production entry point against a disposable local workspace."""

import os
import sys
from tempfile import TemporaryDirectory

from climagrid.operations.cli import main

with TemporaryDirectory(prefix="climagrid-e2e-") as directory:
    sys.argv = [
        "climagrid-dashboard",
        "--host",
        "127.0.0.1",
        "--port",
        os.environ["CLIMAGRID_E2E_PORT"],
        "--data-dir",
        directory,
    ]
    main()
