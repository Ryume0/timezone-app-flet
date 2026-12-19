"""CLI and local development entry point for the Timezone Converter Flet app."""

from __future__ import annotations

from pathlib import Path

import flet as ft

from app import main

_ASSETS_PATH = Path(__file__).resolve().parent / "assets"
_ASSETS_DIR = str(_ASSETS_PATH) if _ASSETS_PATH.is_dir() else None

if __name__ == "__main__":
    ft.run(main, assets_dir=_ASSETS_DIR)
