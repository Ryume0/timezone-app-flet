"""Unit tests for timezone_service and TimezoneConverterApp."""

from __future__ import annotations

import os
import sys
import unittest
from datetime import date, datetime, time, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

# Allow running directly via `python -m unittest` without editable install.
SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from app import TimezoneConverterApp  # noqa: E402
from timezone_service import (  # noqa: E402
    build_conversion,
    convert_time,
    default_source_timezone,
    detect_local_timezone,
    format_time,
    format_timezone_badge,
    format_utc_offset,
    is_valid_timezone,
    list_timezone_options,
    make_aware_datetime,
    parse_time_input,
    shift_instant,
)


class ParseTimeInputTests(unittest.TestCase):
    def test_24h_colon_and_dot(self) -> None:
        self.assertEqual(parse_time_input("14:30"), time(14, 30))
        self.assertEqual(parse_time_input("9:05"), time(9, 5))
        self.assertEqual(parse_time_input("00:00"), time(0, 0))
        self.assertEqual(parse_time_input("23.59"), time(23, 59))

    def test_12h_am_pm(self) -> None:
        self.assertEqual(parse_time_input("2:30 PM"), time(14, 30))
        self.assertEqual(parse_time_input("2:30pm"), time(14, 30))
        self.assertEqual(parse_time_input("12:00 am"), time(0, 0))
        self.assertEqual(parse_time_input("12:00 pm"), time(12, 0))
        self.assertEqual(parse_time_input("9am"), time(9, 0))
        self.assertEqual(parse_time_input("9 p.m."), time(21, 0))

    def test_compact_and_hour_only(self) -> None:
        self.assertEqual(parse_time_input("1430"), time(14, 30))
        self.assertEqual(parse_time_input("930"), time(9, 30))
        self.assertEqual(parse_time_input("0"), time(0, 0))
        self.assertEqual(parse_time_input("14"), time(14, 0))

    def test_invalid_inputs_return_none(self) -> None:
        for raw in ("", "   ", "24:00", "14:60", "14:3", "13:00 pm", "0:00 am", "abc"):
            with self.subTest(raw=raw):
                self.assertIsNone(parse_time_input(raw))


class ConversionTests(unittest.TestCase):
    def test_winter_conversion_ny_to_warsaw(self) -> None:
        result = convert_time(
            wall_time=time(12, 0),
            on_date=date(2026, 1, 15),
            from_tz="America/New_York",
            to_tz="Europe/Warsaw",
        )
        self.assertEqual(result.target_dt.time(), time(18, 0))
        self.assertEqual(result.day_delta, 0)
        self.assertEqual(result.day_delta_label, "Same day")
        self.assertEqual(result.offset_diff_minutes, 360)
        self.assertEqual(result.offset_diff_label, "+6h")

    def test_dst_gap_week_ny_to_warsaw(self) -> None:
        # In mid-March, US has switched to EDT (UTC-4) while Europe is still CET (UTC+1).
        result = convert_time(
            wall_time=time(12, 0),
            on_date=date(2026, 3, 18),
            from_tz="America/New_York",
            to_tz="Europe/Warsaw",
        )
        self.assertEqual(result.target_dt.time(), time(17, 0))
        self.assertEqual(result.offset_diff_label, "+5h")

    def test_crosses_midnight_next_and_previous_day(self) -> None:
        forward = convert_time(
            wall_time=time(22, 30),
            on_date=date(2026, 6, 10),
            from_tz="America/New_York",
            to_tz="Asia/Tokyo",
        )
        self.assertEqual(forward.day_delta, 1)
        self.assertEqual(forward.day_delta_label, "+1 day")
        self.assertEqual(forward.target_dt.date(), date(2026, 6, 11))
        self.assertEqual(forward.target_dt.time(), time(11, 30))

        backward = convert_time(
            wall_time=time(1, 0),
            on_date=date(2026, 6, 10),
            from_tz="Asia/Tokyo",
            to_tz="America/New_York",
        )
        self.assertEqual(backward.day_delta, -1)
        self.assertEqual(backward.day_delta_label, "-1 day")

    def test_half_hour_offset(self) -> None:
        result = convert_time(
            wall_time=time(10, 0),
            on_date=date(2026, 1, 15),
            from_tz="UTC",
            to_tz="Asia/Kolkata",
        )
        self.assertEqual(result.target_dt.time(), time(15, 30))
        self.assertEqual(result.offset_diff_label, "+5h 30m")

    def test_shift_instant_and_formatting(self) -> None:
        dt = make_aware_datetime(date(2026, 12, 18), time(23, 30), "UTC")
        shifted = shift_instant(dt, 60)
        self.assertEqual(shifted.date(), date(2026, 12, 19))
        self.assertEqual(shifted.time(), time(0, 30))
        self.assertEqual(format_time(shifted, use_24h=True), "00:30")
        self.assertEqual(format_time(shifted, use_24h=False), "12:30 AM")
        self.assertEqual(format_utc_offset(shifted), "UTC+00:00")
        self.assertEqual(format_timezone_badge(shifted), "UTC+00:00")

    def test_build_conversion_requires_aware_datetime(self) -> None:
        with self.assertRaises(ValueError):
            build_conversion(datetime(2026, 1, 1, 12, 0), "UTC", "Europe/Warsaw")


class TimezoneCatalogAndDetectionTests(unittest.TestCase):
    def test_list_timezone_options_includes_major_zones(self) -> None:
        options = list_timezone_options(datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc))
        keys = {opt.key for opt in options}
        self.assertIn("UTC", keys)
        self.assertIn("Europe/Warsaw", keys)
        self.assertIn("America/New_York", keys)
        self.assertIn("Asia/Tokyo", keys)
        self.assertEqual(options[0].key, "UTC")

    def test_detect_local_timezone_respects_env_override(self) -> None:
        with patch.dict(os.environ, {"DEFAULT_TIMEZONE": "Europe/Warsaw"}, clear=False):
            self.assertEqual(detect_local_timezone(), "Europe/Warsaw")

    def test_default_source_timezone_differs_from_target(self) -> None:
        self.assertEqual(default_source_timezone("Europe/Warsaw"), "America/New_York")
        self.assertEqual(default_source_timezone("America/New_York"), "UTC")

    def test_is_valid_timezone(self) -> None:
        self.assertTrue(is_valid_timezone("Europe/Warsaw"))
        self.assertFalse(is_valid_timezone("Mars/Olympus_Mons"))
        self.assertFalse(is_valid_timezone(""))


class FakePage:
    """Minimal stand-in for flet.Page to exercise UI controller logic offline."""

    def __init__(self) -> None:
        self.title: str = ""
        self.theme = None
        self.dark_theme = None
        self.theme_mode = None
        self.platform_brightness = None
        self.scroll = None
        self.padding = None
        self.horizontal_alignment = None
        self.controls: list[object] = []
        self.updates: int = 0
        self.dialogs: list[object] = []

    def add(self, *controls: object) -> None:
        self.controls.extend(controls)

    def update(self) -> None:
        self.updates += 1

    def show_dialog(self, dialog: object) -> None:
        self.dialogs.append(dialog)


class TimezoneConverterAppTests(unittest.TestCase):
    def test_bidirectional_updates_and_swap(self) -> None:
        page = FakePage()
        with patch.dict(os.environ, {"DEFAULT_TIMEZONE": "Europe/Warsaw"}, clear=False):
            app = TimezoneConverterApp(page)  # type: ignore[arg-type]

        app._instant = make_aware_datetime(
            date(2026, 1, 15), time(12, 0), "America/New_York"
        )
        app._render_state()

        self.assertEqual(app._source_panel._clock_text.value, "12:00")
        self.assertEqual(app._target_panel._clock_text.value, "18:00")

        # Typing on the left updates the right instantly.
        app._handle_source_text_change("15:30")
        self.assertEqual(app._source_panel._clock_text.value, "15:30")
        self.assertEqual(app._target_panel._clock_text.value, "21:30")

        # Adjusting on the right updates the left instantly.
        app._handle_target_text_change("20:00")
        self.assertEqual(app._target_panel._clock_text.value, "20:00")
        self.assertEqual(app._source_panel._clock_text.value, "14:00")

        # Nudging +60m shifts both sides by 1 hour.
        app._handle_nudge_minutes(60)
        self.assertEqual(app._source_panel._clock_text.value, "15:00")
        self.assertEqual(app._target_panel._clock_text.value, "21:00")

        # Swapping flips source and target zones while keeping the instant.
        app._handle_swap(SimpleNamespace())  # type: ignore[arg-type]
        self.assertEqual(app._source_tz, "Europe/Warsaw")
        self.assertEqual(app._target_tz, "America/New_York")
        self.assertEqual(app._source_panel._clock_text.value, "21:00")
        self.assertEqual(app._target_panel._clock_text.value, "15:00")

        # Toggling 12h/24h updates both clocks.
        app._handle_toggle_format(SimpleNamespace())  # type: ignore[arg-type]
        self.assertEqual(app._source_panel._clock_text.value, "09:00 PM")
        self.assertEqual(app._target_panel._clock_text.value, "03:00 PM")

    def test_theme_toggle_respects_system_dark_brightness(self) -> None:
        import flet as ft

        page = FakePage()
        page.platform_brightness = ft.Brightness.DARK
        with patch.dict(os.environ, {"DEFAULT_TIMEZONE": "Europe/Warsaw"}, clear=False):
            app = TimezoneConverterApp(page)  # type: ignore[arg-type]

        app._handle_toggle_theme(SimpleNamespace())  # type: ignore[arg-type]
        self.assertEqual(page.theme_mode, ft.ThemeMode.LIGHT)
        app._handle_toggle_theme(SimpleNamespace())  # type: ignore[arg-type]
        self.assertEqual(page.theme_mode, ft.ThemeMode.DARK)


class AsgiSubpathTests(unittest.TestCase):
    def test_subpath_html_and_websocket(self) -> None:
        try:
            import flet as ft
            import flet_web  # noqa: F401
            from fastapi.testclient import TestClient
        except ImportError:
            self.skipTest("flet-web/fastapi not installed in this environment")

        from app import main as app_main

        with patch.dict(os.environ, {"FLET_WEB_APP_PATH": "/timezone"}, clear=False):
            asgi_app = ft.run(
                app_main,
                assets_dir=str(SRC_DIR / "assets"),
                export_asgi_app=True,
            )

        with TestClient(asgi_app) as client:
            resp = client.get("/timezone/")
            self.assertEqual(resp.status_code, 200)
            self.assertIn('<base href="/timezone/">', resp.text)
            self.assertIn('flet.webSocketEndpoint="/timezone/ws"', resp.text)

            redirect = client.get("/timezone", follow_redirects=False)
            self.assertIn(redirect.status_code, (301, 302, 307, 308))

            with client.websocket_connect("/timezone/ws"):
                pass


if __name__ == "__main__":
    unittest.main()
