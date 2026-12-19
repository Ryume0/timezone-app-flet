"""Production ASGI entry point for running behind Uvicorn and Nginx.

Configure the subpath with ``FLET_WEB_APP_PATH`` (e.g. ``/timezone``) and launch with::

    uvicorn server:app --app-dir src --host 0.0.0.0 --port 8000 \\
        --proxy-headers --forwarded-allow-ips="*"
"""

from __future__ import annotations

import os
from pathlib import Path

import flet as ft

from app import main

ASSETS_DIR = str(Path(__file__).resolve().parent / "assets")
NO_CDN = os.getenv("FLET_NO_CDN", "").strip().lower() in {"1", "true", "yes"}

app = ft.run(
    main,
    assets_dir=ASSETS_DIR,
    no_cdn=NO_CDN,
    export_asgi_app=True,
)
