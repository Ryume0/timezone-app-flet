"""CLI and local development entry point for the Timezone Converter Flet app."""

from __future__ import annotations

import flet as ft

from app import main

if __name__ == "__main__":
    ft.run(main)
