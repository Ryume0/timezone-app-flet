"""Production ASGI entry point for running behind Uvicorn and Nginx.

Configure the subpath with ``FLET_WEB_APP_PATH`` (e.g. ``/timezone``) and launch with::

    uvicorn server:app --app-dir src --host 0.0.0.0 --port 8000 \\
        --proxy-headers --forwarded-allow-ips="*"
"""

from __future__ import annotations

import flet as ft

from app import main

app = ft.run(main, export_asgi_app=True)
