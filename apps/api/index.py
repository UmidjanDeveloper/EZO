"""Vercel entry point: the EZO API as one Python function (deployment profile "serverless").

Vercel's FastAPI preset finds the module-level `app` here. `src/` is put on the import path
so the package and its data files (config/*.toml) are read from this directory, exactly as
in development; nothing is installed into site-packages.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from ezo_api.main import create_app

app = create_app()
