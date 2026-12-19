"""Unit and integration tests for timezone_service, components, app, server, and Dockerfile."""

from __future__ import annotations

import os
import re
import sys
import unittest
from datetime import date, datetime, time, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

# Allow running directly via `python -m unittest` without editable install.
REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import app as app_module  # noqa: E402
from app import TimezoneConverterApp  # noqa: E402
from components import TimezonePanel  # noqa: E402
from timezone_service import (  # noqa: E402
    _list_timezone_options_for_utc_hour,
    build_conversion,
    convert_time,
    default_source_timezone,
    detect_local_timezone,
    format_date,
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
        self.assertEqual(parse_time_input("0:00"), time(0, 0))
        self.assertEqual(parse_time_input("00:00"), time(0, 0))
        self.assertEqual(parse_time_input("0.00"), time(0, 0))
        self.assertEqual(parse_time_input("9:05"), time(9, 5))
        self.assertEqual(parse_time_input("14:30"), time(14, 30))
        self.assertEqual(parse_time_input("23:59"), time(23, 59))
        self.assertEqual(parse_time_input("23.59"), time(23, 59))

    def test_12h_am_pm_midnight_noon_and_variants(self) -> None:
        self.assertEqual(parse_time_input("12:00 am"), time(0, 0))
        self.assertEqual(parse_time_input("12 am"), time(0, 0))
        self.assertEqual(parse_time_input("12:30 AM"), time(0, 30))
        self.assertEqual(parse_time_input("12:00 pm"), time(12, 0))
        self.assertEqual(parse_time_input("12 pm"), time(12, 0))
        self.assertEqual(parse_time_input("12:45 PM"), time(12, 45))
        self.assertEqual(parse_time_input("2:30 PM"), time(14, 30))
        self.assertEqual(parse_time_input("2:30pm"), time(14, 30))
        self.assertEqual(parse_time_input("9am"), time(9, 0))
        self.assertEqual(parse_time_input("9 p.m."), time(21, 0))
        self.assertEqual(parse_time_input("1:05 a.m."), time(1, 5))
        self.assertEqual(parse_time_input("11.45pm"), time(23, 45))
        self.assertEqual(parse_time_input("7a"), time(7, 0))
        self.assertEqual(parse_time_input("7p"), time(19, 0))
        self.assertEqual(parse_time_input("11:59 pm"), time(23, 59))

    def test_compact_and_hour_only(self) -> None:
        self.assertEqual(parse_time_input("0000"), time(0, 0))
        self.assertEqual(parse_time_input("000"), time(0, 0))
        self.assertEqual(parse_time_input("001"), time(0, 1))
        self.assertEqual(parse_time_input("930"), time(9, 30))
        self.assertEqual(parse_time_input("0930"), time(9, 30))
        self.assertEqual(parse_time_input("1430"), time(14, 30))
        self.assertEqual(parse_time_input("2359"), time(23, 59))
        self.assertEqual(parse_time_input("0"), time(0, 0))
        self.assertEqual(parse_time_input("00"), time(0, 0))
        self.assertEqual(parse_time_input("9"), time(9, 0))
        self.assertEqual(parse_time_input("14"), time(14, 0))
        self.assertEqual(parse_time_input("23"), time(23, 0))

    def test_whitespace_handling(self) -> None:
        self.assertEqual(parse_time_input("  0:00  "), time(0, 0))
        self.assertEqual(parse_time_input("\t14 : 30\n"), time(14, 30))
        self.assertEqual(parse_time_input("  9 . 05  "), time(9, 5))
        self.assertEqual(parse_time_input("  12 : 00  am  "), time(0, 0))
        self.assertEqual(parse_time_input("  12   pm "), time(12, 0))
        self.assertEqual(parse_time_input("  0000  "), time(0, 0))
        self.assertEqual(parse_time_input("  2359  "), time(23, 59))

    def test_invalid_inputs_return_none(self) -> None:
        invalid_samples = (
            "",
            "   ",
            "\t\n",
            "24:00",
            "25:00",
            "24",
            "25",
            "99",
            "14:60",
            "14:99",
            "14:3",
            "13:00 pm",
            "13am",
            "0:00 am",
            "0:30 pm",
            "0am",
            "12:60 pm",
            "2400",
            "2360",
            "1260",
            "999",
            "12345",
            "-1:00",
            "12:30:45",
            "12:30 pm extra",
            ":30",
            "12:",
            "abc",
            "noon",
        )
        for raw in invalid_samples:
            with self.subTest(raw=raw):
                self.assertIsNone(parse_time_input(raw))


class ConversionTests(unittest.TestCase):
    def test_winter_and_summer_conversion_ny_to_warsaw(self) -> None:
        winter = convert_time(
            wall_time=time(12, 0),
            on_date=date(2026, 1, 15),
            from_tz="America/New_York",
            to_tz="Europe/Warsaw",
        )
        self.assertEqual(winter.target_dt.time(), time(18, 0))
        self.assertEqual(winter.day_delta, 0)
        self.assertEqual(winter.day_delta_label, "Same day")
        self.assertEqual(winter.offset_diff_minutes, 360)
        self.assertEqual(winter.offset_diff_label, "+6h")

        summer = convert_time(
            wall_time=time(12, 0),
            on_date=date(2026, 7, 15),
            from_tz="America/New_York",
            to_tz="Europe/Warsaw",
        )
        self.assertEqual(summer.target_dt.time(), time(18, 0))
        self.assertEqual(summer.offset_diff_minutes, 360)
        self.assertEqual(summer.offset_diff_label, "+6h")

    def test_dst_gap_weeks_us_vs_eu(self) -> None:
        # Mid-March: US has switched to EDT (UTC-4) while Europe is still CET (UTC+1).
        spring_gap = convert_time(
            wall_time=time(12, 0),
            on_date=date(2026, 3, 18),
            from_tz="America/New_York",
            to_tz="Europe/Warsaw",
        )
        self.assertEqual(spring_gap.target_dt.time(), time(17, 0))
        self.assertEqual(spring_gap.offset_diff_minutes, 300)
        self.assertEqual(spring_gap.offset_diff_label, "+5h")

        # Late October: Europe has fallen back to CET (UTC+1) while US is still EDT (UTC-4).
        fall_gap = convert_time(
            wall_time=time(12, 0),
            on_date=date(2026, 10, 28),
            from_tz="America/New_York",
            to_tz="Europe/Warsaw",
        )
        self.assertEqual(fall_gap.target_dt.time(), time(17, 0))
        self.assertEqual(fall_gap.offset_diff_minutes, 300)
        self.assertEqual(fall_gap.offset_diff_label, "+5h")

    def test_dst_spring_forward_transitions(self) -> None:
        # America/New_York springs forward on 2026-03-08 at 02:00 -> 03:00.
        ny_before = make_aware_datetime(date(2026, 3, 8), time(1, 30), "America/New_York")
        ny_after = shift_instant(ny_before, 60)
        self.assertEqual(format_utc_offset(ny_before), "UTC-05:00")
        self.assertEqual(ny_after.time(), time(3, 30))
        self.assertEqual(format_utc_offset(ny_after), "UTC-04:00")

        # Europe/Warsaw springs forward on 2026-03-29 at 02:00 -> 03:00.
        waw_before = make_aware_datetime(date(2026, 3, 29), time(1, 30), "Europe/Warsaw")
        waw_after = shift_instant(waw_before, 60)
        self.assertEqual(format_utc_offset(waw_before), "UTC+01:00")
        self.assertEqual(waw_after.time(), time(3, 30))
        self.assertEqual(format_utc_offset(waw_after), "UTC+02:00")

        # UTC instant crossing the US spring-forward boundary.
        utc_before = convert_time(time(6, 30), date(2026, 3, 8), "UTC", "America/New_York")
        utc_after = convert_time(time(7, 30), date(2026, 3, 8), "UTC", "America/New_York")
        self.assertEqual(utc_before.target_dt.time(), time(1, 30))
        self.assertEqual(utc_after.target_dt.time(), time(3, 30))

    def test_dst_fall_back_transitions(self) -> None:
        # America/New_York falls back on 2026-11-01 at 02:00 -> 01:00.
        ny_start = make_aware_datetime(date(2026, 11, 1), time(0, 30), "America/New_York")
        first_0130 = shift_instant(ny_start, 60)
        second_0130 = shift_instant(ny_start, 120)
        after_0230 = shift_instant(ny_start, 180)

        self.assertEqual(first_0130.time(), time(1, 30))
        self.assertEqual(first_0130.fold, 0)
        self.assertEqual(format_utc_offset(first_0130), "UTC-04:00")

        self.assertEqual(second_0130.time(), time(1, 30))
        self.assertEqual(second_0130.fold, 1)
        self.assertEqual(format_utc_offset(second_0130), "UTC-05:00")

        self.assertEqual(after_0230.time(), time(2, 30))
        self.assertEqual(format_utc_offset(after_0230), "UTC-05:00")

        # Europe/Warsaw falls back on 2026-10-25 at 03:00 -> 02:00.
        waw_start = make_aware_datetime(date(2026, 10, 25), time(1, 30), "Europe/Warsaw")
        waw_first = shift_instant(waw_start, 60)
        waw_second = shift_instant(waw_start, 120)
        self.assertEqual(waw_first.time(), time(2, 30))
        self.assertEqual(waw_first.fold, 0)
        self.assertEqual(format_utc_offset(waw_first), "UTC+02:00")
        self.assertEqual(waw_second.time(), time(2, 30))
        self.assertEqual(waw_second.fold, 1)
        self.assertEqual(format_utc_offset(waw_second), "UTC+01:00")

    def test_crosses_midnight_next_previous_and_multi_day(self) -> None:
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

        # Extreme +25h span across date line produces +2 / -2 days.
        plus_two = convert_time(
            wall_time=time(23, 30),
            on_date=date(2026, 1, 15),
            from_tz="Pacific/Pago_Pago",
            to_tz="Pacific/Kiritimati",
        )
        self.assertEqual(plus_two.day_delta, 2)
        self.assertEqual(plus_two.day_delta_label, "+2 days")
        self.assertEqual(plus_two.target_dt.date(), date(2026, 1, 17))
        self.assertEqual(plus_two.target_dt.time(), time(0, 30))

        minus_two = convert_time(
            wall_time=time(0, 30),
            on_date=date(2026, 1, 17),
            from_tz="Pacific/Kiritimati",
            to_tz="Pacific/Pago_Pago",
        )
        self.assertEqual(minus_two.day_delta, -2)
        self.assertEqual(minus_two.day_delta_label, "-2 days")

    def test_half_hour_and_45_minute_offsets(self) -> None:
        kolkata = convert_time(
            wall_time=time(10, 0),
            on_date=date(2026, 1, 15),
            from_tz="UTC",
            to_tz="Asia/Kolkata",
        )
        self.assertEqual(kolkata.target_dt.time(), time(15, 30))
        self.assertEqual(kolkata.offset_diff_label, "+5h 30m")
        self.assertEqual(format_utc_offset(kolkata.target_dt), "UTC+05:30")

        kathmandu = convert_time(
            wall_time=time(10, 0),
            on_date=date(2026, 1, 15),
            from_tz="UTC",
            to_tz="Asia/Kathmandu",
        )
        self.assertEqual(kathmandu.target_dt.time(), time(15, 45))
        self.assertEqual(kathmandu.offset_diff_minutes, 345)
        self.assertEqual(kathmandu.offset_diff_label, "+5h 45m")
        self.assertEqual(format_utc_offset(kathmandu.target_dt), "UTC+05:45")
        # Numeric tzname like '+0545' should not be duplicated in the badge.
        self.assertEqual(format_timezone_badge(kathmandu.target_dt), "UTC+05:45")

        # Sub-hour difference between Kolkata (+05:30) and Kathmandu (+05:45).
        sub_hour = convert_time(
            wall_time=time(15, 30),
            on_date=date(2026, 1, 15),
            from_tz="Asia/Kolkata",
            to_tz="Asia/Kathmandu",
        )
        self.assertEqual(sub_hour.offset_diff_minutes, 15)
        self.assertEqual(sub_hour.offset_diff_label, "+15m")

        sub_hour_rev = convert_time(
            wall_time=time(15, 45),
            on_date=date(2026, 1, 15),
            from_tz="Asia/Kathmandu",
            to_tz="Asia/Kolkata",
        )
        self.assertEqual(sub_hour_rev.offset_diff_minutes, -15)
        self.assertEqual(sub_hour_rev.offset_diff_label, "-15m")

        # Negative half-hour offset (Newfoundland) across winter/summer DST.
        st_johns_winter = convert_time(
            wall_time=time(12, 0),
            on_date=date(2026, 1, 15),
            from_tz="UTC",
            to_tz="America/St_Johns",
        )
        self.assertEqual(st_johns_winter.target_dt.time(), time(8, 30))
        self.assertEqual(st_johns_winter.offset_diff_label, "-3h 30m")
        self.assertEqual(format_utc_offset(st_johns_winter.target_dt), "UTC-03:30")

        st_johns_summer = convert_time(
            wall_time=time(12, 0),
            on_date=date(2026, 7, 15),
            from_tz="UTC",
            to_tz="America/St_Johns",
        )
        self.assertEqual(st_johns_summer.target_dt.time(), time(9, 30))
        self.assertEqual(st_johns_summer.offset_diff_label, "-2h 30m")

        # Chatham Islands (+12:45 standard / +13:45 southern summer DST).
        chatham_summer = convert_time(
            wall_time=time(10, 0),
            on_date=date(2026, 1, 15),
            from_tz="UTC",
            to_tz="Pacific/Chatham",
        )
        self.assertEqual(chatham_summer.target_dt.time(), time(23, 45))
        self.assertEqual(chatham_summer.offset_diff_label, "+13h 45m")

        chatham_winter = convert_time(
            wall_time=time(10, 0),
            on_date=date(2026, 7, 15),
            from_tz="UTC",
            to_tz="Pacific/Chatham",
        )
        self.assertEqual(chatham_winter.target_dt.time(), time(22, 45))
        self.assertEqual(chatham_winter.offset_diff_label, "+12h 45m")

    def test_same_offset_label(self) -> None:
        result = convert_time(
            wall_time=time(14, 0),
            on_date=date(2026, 1, 15),
            from_tz="Europe/Warsaw",
            to_tz="Europe/Berlin",
        )
        self.assertEqual(result.offset_diff_minutes, 0)
        self.assertEqual(result.offset_diff_label, "Same offset")

    def test_shift_instant_and_formatting(self) -> None:
        dt = make_aware_datetime(date(2026, 12, 18), time(23, 30), "UTC")
        shifted = shift_instant(dt, 60)
        self.assertEqual(shifted.date(), date(2026, 12, 19))
        self.assertEqual(shifted.time(), time(0, 30))
        self.assertEqual(format_time(shifted, use_24h=True), "00:30")
        self.assertEqual(format_time(shifted, use_24h=False), "12:30 AM")
        self.assertEqual(format_time(time(0, 0), use_24h=False), "12:00 AM")
        self.assertEqual(format_time(time(12, 0), use_24h=False), "12:00 PM")
        self.assertEqual(format_time(time(15, 5), use_24h=False), "03:05 PM")
        self.assertEqual(format_date(shifted), "Sat, 19 Dec 2026")
        self.assertEqual(format_utc_offset(shifted), "UTC+00:00")
        self.assertEqual(format_timezone_badge(shifted), "UTC+00:00")

        warsaw_dt = make_aware_datetime(date(2026, 1, 15), time(12, 0), "Europe/Warsaw")
        self.assertEqual(format_timezone_badge(warsaw_dt), "CET · UTC+01:00")

    def test_naive_datetime_rejected(self) -> None:
        naive = datetime(2026, 1, 1, 12, 0)
        with self.assertRaises(ValueError):
            build_conversion(naive, "UTC", "Europe/Warsaw")
        with self.assertRaises(ValueError):
            shift_instant(naive, 15)


class TimezoneCatalogAndDetectionTests(unittest.TestCase):
    def test_list_timezone_options_includes_major_zones_and_filters_legacy(self) -> None:
        options = list_timezone_options(datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc))
        keys = [opt.key for opt in options]
        key_set = set(keys)
        self.assertIn("UTC", key_set)
        self.assertIn("Europe/Warsaw", key_set)
        self.assertIn("America/New_York", key_set)
        self.assertIn("Asia/Tokyo", key_set)
        self.assertIn("Asia/Kathmandu", key_set)
        self.assertEqual(keys[0], "UTC")
        self.assertEqual(keys[1:], sorted(keys[1:]))
        # Legacy/POSIX aliases outside preferred regions should be excluded.
        self.assertNotIn("Etc/GMT", key_set)
        self.assertNotIn("EST", key_set)

    def test_list_timezone_options_caches_within_same_utc_hour(self) -> None:
        _list_timezone_options_for_utc_hour.cache_clear()

        t1 = datetime(2026, 1, 15, 12, 5, tzinfo=timezone.utc)
        t2 = datetime(2026, 1, 15, 12, 55, tzinfo=timezone.utc)
        # 13:30+01:00 is 12:30 UTC (same UTC hour).
        t3 = make_aware_datetime(date(2026, 1, 15), time(13, 30), "Europe/Warsaw")

        opts1 = list_timezone_options(t1)
        info_after_first = _list_timezone_options_for_utc_hour.cache_info()
        self.assertEqual(info_after_first.misses, 1)
        self.assertEqual(info_after_first.hits, 0)

        opts2 = list_timezone_options(t2)
        opts3 = list_timezone_options(t3)
        info_after_third = _list_timezone_options_for_utc_hour.cache_info()
        self.assertEqual(info_after_third.misses, 1)
        self.assertEqual(info_after_third.hits, 2)
        self.assertEqual(opts1, opts2)
        self.assertEqual(opts1, opts3)

        # Returned list must be a fresh copy so caller mutations don't poison the cache.
        original_len = len(opts1)
        opts1.clear()
        self.assertEqual(len(list_timezone_options(t1)), original_len)

    def test_list_timezone_options_reflects_dst_offset_changes_across_dates(self) -> None:
        winter_by_key = {
            opt.key: opt
            for opt in list_timezone_options(datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc))
        }
        summer_by_key = {
            opt.key: opt
            for opt in list_timezone_options(datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc))
        }

        self.assertEqual(winter_by_key["America/New_York"].offset_minutes, -300)
        self.assertIn("UTC-05:00", winter_by_key["America/New_York"].label)
        self.assertEqual(summer_by_key["America/New_York"].offset_minutes, -240)
        self.assertIn("UTC-04:00", summer_by_key["America/New_York"].label)

        self.assertEqual(winter_by_key["Europe/Warsaw"].offset_minutes, 60)
        self.assertIn("UTC+01:00", winter_by_key["Europe/Warsaw"].label)
        self.assertEqual(summer_by_key["Europe/Warsaw"].offset_minutes, 120)
        self.assertIn("UTC+02:00", summer_by_key["Europe/Warsaw"].label)

        # Zones without DST keep identical offsets across seasons.
        self.assertEqual(winter_by_key["Asia/Kathmandu"].offset_minutes, 345)
        self.assertEqual(summer_by_key["Asia/Kathmandu"].offset_minutes, 345)

    def test_detect_local_timezone_respects_env_overrides(self) -> None:
        with patch.dict(os.environ, {"DEFAULT_TIMEZONE": "Europe/Warsaw"}, clear=False):
            self.assertEqual(detect_local_timezone(), "Europe/Warsaw")

        with patch.dict(
            os.environ,
            {"DEFAULT_TIMEZONE": "", "TZ": ":Asia/Tokyo"},
            clear=False,
        ):
            self.assertEqual(detect_local_timezone(), "Asia/Tokyo")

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


class TimezonePanelTests(unittest.TestCase):
    def _make_panel(self) -> tuple[TimezonePanel, list[str]]:
        tz_changes: list[str] = []
        options = list_timezone_options(datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc))
        panel = TimezonePanel(
            eyebrow="To",
            title="Your Timezone",
            timezone_options=options,
            initial_tz="Europe/Warsaw",
            emphasized=True,
            on_timezone_change=tz_changes.append,
            on_time_text_change=lambda _: None,
            on_time_text_commit=lambda: None,
            on_pick_time=lambda _: None,
            on_nudge_minutes=lambda _: None,
        )
        return panel, tz_changes

    def test_day_delta_badge_visibility(self) -> None:
        panel, _ = self._make_panel()
        dt = make_aware_datetime(date(2026, 1, 15), time(18, 0), "Europe/Warsaw")

        # Hidden when label is None or "Same day".
        panel.sync(dt=dt, tz_key="Europe/Warsaw", use_24h=True, day_delta_label=None)
        self.assertFalse(panel._day_delta_badge.visible)

        panel.sync(dt=dt, tz_key="Europe/Warsaw", use_24h=True, day_delta_label="Same day")
        self.assertFalse(panel._day_delta_badge.visible)

        # Shown for positive and negative day deltas.
        panel.sync(dt=dt, tz_key="Europe/Warsaw", use_24h=True, day_delta_label="+1 day")
        self.assertTrue(panel._day_delta_badge.visible)
        self.assertEqual(panel._day_delta_text.value, "+1 day")

        panel.sync(dt=dt, tz_key="Europe/Warsaw", use_24h=True, day_delta_label="-1 day")
        self.assertTrue(panel._day_delta_badge.visible)
        self.assertEqual(panel._day_delta_text.value, "-1 day")

        panel.sync(dt=dt, tz_key="Europe/Warsaw", use_24h=True, day_delta_label="+2 days")
        self.assertTrue(panel._day_delta_badge.visible)
        self.assertEqual(panel._day_delta_text.value, "+2 days")

        # Returning to "Same day" hides the badge again.
        panel.sync(dt=dt, tz_key="Europe/Warsaw", use_24h=True, day_delta_label="Same day")
        self.assertFalse(panel._day_delta_badge.visible)

    def test_timezone_select_validates_known_keys(self) -> None:
        panel, tz_changes = self._make_panel()
        panel._handle_timezone_select(SimpleNamespace(control=SimpleNamespace(value="")))  # type: ignore[arg-type]
        panel._handle_timezone_select(SimpleNamespace(control=SimpleNamespace(value="Mars/Phobos")))  # type: ignore[arg-type]
        self.assertEqual(tz_changes, [])

        panel._handle_timezone_select(SimpleNamespace(control=SimpleNamespace(value="Asia/Tokyo")))  # type: ignore[arg-type]
        self.assertEqual(tz_changes, ["Asia/Tokyo"])


class TimezoneConverterAppTests(unittest.TestCase):
    def _make_app(
        self,
        *,
        default_tz: str = "Europe/Warsaw",
        instant: datetime | None = None,
    ) -> tuple[TimezoneConverterApp, FakePage]:
        page = FakePage()
        with patch.dict(os.environ, {"DEFAULT_TIMEZONE": default_tz}, clear=False):
            app = TimezoneConverterApp(page)  # type: ignore[arg-type]
        if instant is not None:
            app._instant = instant
            app._refresh_dropdown_offsets()
            app._render_state()
        return app, page

    def test_bidirectional_updates_and_swap(self) -> None:
        app, _ = self._make_app(
            instant=make_aware_datetime(date(2026, 1, 15), time(12, 0), "America/New_York")
        )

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

    def test_changing_source_timezone_keeps_source_wall_clock_fixed(self) -> None:
        # 2026-01-15 12:00 America/New_York (UTC-5) -> 18:00 Europe/Warsaw (UTC+1).
        app, _ = self._make_app(
            instant=make_aware_datetime(date(2026, 1, 15), time(12, 0), "America/New_York")
        )
        original_utc = app._instant.astimezone(timezone.utc)

        # Switching source to Asia/Tokyo (UTC+9) keeps 12:00 wall-clock on the left.
        app._handle_source_tz_change("Asia/Tokyo")

        self.assertEqual(app._source_tz, "Asia/Tokyo")
        self.assertEqual(app._target_tz, "Europe/Warsaw")
        self.assertEqual(app._source_panel._clock_text.value, "12:00")
        self.assertEqual(app._source_panel._date_text.value, "Thu, 15 Jan 2026")
        # 12:00 JST (03:00 UTC) -> 04:00 CET in Warsaw.
        self.assertEqual(app._target_panel._clock_text.value, "04:00")
        self.assertEqual(app._target_panel._date_text.value, "Thu, 15 Jan 2026")
        self.assertEqual(app._offset_summary.value, "-8h")
        self.assertNotEqual(app._instant.astimezone(timezone.utc), original_utc)

    def test_changing_target_timezone_keeps_instant_fixed(self) -> None:
        # 2026-01-15 12:00 America/New_York = 17:00 UTC.
        app, _ = self._make_app(
            instant=make_aware_datetime(date(2026, 1, 15), time(12, 0), "America/New_York")
        )
        original_utc = app._instant.astimezone(timezone.utc)

        # Switching target to Asia/Tokyo (UTC+9) keeps the instant at 17:00 UTC.
        app._handle_target_tz_change("Asia/Tokyo")

        self.assertEqual(app._instant.astimezone(timezone.utc), original_utc)
        self.assertEqual(app._source_tz, "America/New_York")
        self.assertEqual(app._target_tz, "Asia/Tokyo")
        self.assertEqual(app._source_panel._clock_text.value, "12:00")
        self.assertEqual(app._target_panel._clock_text.value, "02:00")
        self.assertEqual(app._target_panel._date_text.value, "Fri, 16 Jan 2026")
        self.assertEqual(app._offset_summary.value, "+14h")
        self.assertFalse(app._source_panel._day_delta_badge.visible)
        self.assertTrue(app._target_panel._day_delta_badge.visible)
        self.assertEqual(app._target_panel._day_delta_text.value, "+1 day")

    def test_invalid_time_text_shows_error_and_commit_restores_canonical(self) -> None:
        initial_instant = make_aware_datetime(date(2026, 1, 15), time(12, 0), "America/New_York")
        app, _ = self._make_app(instant=initial_instant)

        # Invalid source input shows inline error without changing the instant.
        app._source_panel._time_input.value = "not-a-time"
        app._handle_source_text_change("not-a-time")
        self.assertEqual(app._source_panel._time_input.error, "Use HH:MM or 2:30 PM")
        self.assertIsNone(app._target_panel._time_input.error)
        self.assertEqual(app._instant, initial_instant)
        self.assertEqual(app._source_panel._clock_text.value, "12:00")
        self.assertEqual(app._target_panel._clock_text.value, "18:00")

        # Clearing to whitespace clears the inline error without crashing.
        app._source_panel._time_input.value = "   "
        app._handle_source_text_change("   ")
        self.assertIsNone(app._source_panel._time_input.error)
        self.assertEqual(app._instant, initial_instant)

        # Committing after invalid source input clears the error and restores canonical text.
        app._source_panel._time_input.value = "25:99"
        app._handle_source_text_change("25:99")
        self.assertEqual(app._source_panel._time_input.error, "Use HH:MM or 2:30 PM")
        app._handle_commit_inputs()
        self.assertIsNone(app._source_panel._time_input.error)
        self.assertEqual(app._source_panel._time_input.value, "12:00")
        self.assertEqual(app._target_panel._time_input.value, "18:00")

        # Invalid target input shows error on target panel only and restores on commit.
        app._target_panel._time_input.value = "99:99"
        app._handle_target_text_change("99:99")
        self.assertEqual(app._target_panel._time_input.error, "Use HH:MM or 2:30 PM")
        self.assertIsNone(app._source_panel._time_input.error)
        self.assertEqual(app._instant, initial_instant)

        app._handle_commit_inputs()
        self.assertIsNone(app._target_panel._time_input.error)
        self.assertEqual(app._target_panel._time_input.value, "18:00")
        self.assertEqual(app._source_panel._time_input.value, "12:00")

    def test_now_reset_updates_instant_and_refreshes_dropdown_offsets(self) -> None:
        # Start on a summer date (NY is UTC-04:00, Warsaw is UTC+02:00).
        summer_instant = datetime(2026, 7, 15, 16, 0, tzinfo=timezone.utc)
        app, _ = self._make_app(instant=summer_instant)
        self.assertIn("UTC-04:00", app._source_panel._tz_dropdown.text)

        # Simulate clicking "Now" during winter (NY is UTC-05:00, Warsaw is UTC+01:00).
        fake_now = datetime(2026, 1, 15, 9, 45, 37, 654321, tzinfo=timezone.utc)
        with patch.object(app_module, "datetime") as mock_dt:
            mock_dt.now.return_value = fake_now
            app._handle_reset_now(SimpleNamespace())  # type: ignore[arg-type]

        self.assertEqual(app._instant, datetime(2026, 1, 15, 9, 45, tzinfo=timezone.utc))
        self.assertEqual(app._source_panel._clock_text.value, "04:45")
        self.assertEqual(app._target_panel._clock_text.value, "10:45")
        self.assertIn("UTC-05:00", app._source_panel._tz_dropdown.text)
        self.assertIn("UTC+01:00", app._target_panel._tz_dropdown.text)

    def test_day_delta_badge_updates_across_midnight_in_app(self) -> None:
        # Same day: both badges hidden.
        app, _ = self._make_app(
            default_tz="Asia/Tokyo",
            instant=make_aware_datetime(date(2026, 6, 10), time(10, 0), "America/New_York"),
        )
        self.assertFalse(app._source_panel._day_delta_badge.visible)
        self.assertFalse(app._target_panel._day_delta_badge.visible)

        # Target crosses into next day (+1 day).
        app._handle_source_text_change("22:30")
        self.assertFalse(app._source_panel._day_delta_badge.visible)
        self.assertTrue(app._target_panel._day_delta_badge.visible)
        self.assertEqual(app._target_panel._day_delta_text.value, "+1 day")

        # Swap and pick early morning in Tokyo so NY is previous day (-1 day).
        app._handle_swap(SimpleNamespace())  # type: ignore[arg-type]
        app._handle_source_text_change("01:00")
        self.assertFalse(app._source_panel._day_delta_badge.visible)
        self.assertTrue(app._target_panel._day_delta_badge.visible)
        self.assertEqual(app._target_panel._day_delta_text.value, "-1 day")

    def test_time_pickers_and_date_picker_update_state_and_dst_offsets(self) -> None:
        app, page = self._make_app(
            instant=make_aware_datetime(date(2026, 1, 15), time(12, 0), "America/New_York")
        )
        app._handle_source_time_pick(time(8, 15))
        self.assertEqual(app._source_panel._clock_text.value, "08:15")
        self.assertEqual(app._target_panel._clock_text.value, "14:15")

        app._handle_target_time_pick(time(19, 45))
        self.assertEqual(app._target_panel._clock_text.value, "19:45")
        self.assertEqual(app._source_panel._clock_text.value, "13:45")

        # Open date picker and move to US/EU DST gap week (2026-03-18: +5h instead of +6h).
        app._handle_open_date_picker(SimpleNamespace())  # type: ignore[arg-type]
        self.assertEqual(len(page.dialogs), 1)
        picker = page.dialogs[-1]
        picker.on_change(SimpleNamespace(control=SimpleNamespace(value=datetime(2026, 3, 18, 0, 0))))  # type: ignore[attr-defined]
        self.assertEqual(app._source_panel._clock_text.value, "13:45")
        self.assertEqual(app._target_panel._clock_text.value, "18:45")
        self.assertEqual(app._offset_summary.value, "+5h")
        self.assertIn("UTC-04:00", app._source_panel._tz_dropdown.text)
        self.assertIn("UTC+01:00", app._target_panel._tz_dropdown.text)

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
    def _build_asgi_app(self, app_path: str):
        try:
            import flet as ft
            import flet_web  # noqa: F401
            from fastapi.testclient import TestClient
        except ImportError:
            self.skipTest("flet-web/fastapi not installed in this environment")

        from app import main as app_main

        with patch.dict(os.environ, {"FLET_WEB_APP_PATH": app_path}, clear=False):
            asgi_app = ft.run(
                app_main,
                assets_dir=str(SRC_DIR / "assets"),
                export_asgi_app=True,
            )
        return asgi_app, TestClient

    def test_subpath_html_and_websocket(self) -> None:
        asgi_app, TestClient = self._build_asgi_app("/timezone")

        with TestClient(asgi_app) as client:
            resp = client.get("/timezone/")
            self.assertEqual(resp.status_code, 200)
            self.assertIn('<base href="/timezone/">', resp.text)
            self.assertIn('flet.webSocketEndpoint="/timezone/ws"', resp.text)

            redirect = client.get("/timezone", follow_redirects=False)
            self.assertIn(redirect.status_code, (301, 302, 307, 308))
            self.assertTrue(redirect.headers.get("location", "").endswith("/timezone/"))

            with client.websocket_connect("/timezone/ws"):
                pass

    def test_root_mount_html_and_websocket(self) -> None:
        asgi_app, TestClient = self._build_asgi_app("")

        with TestClient(asgi_app) as client:
            resp = client.get("/")
            self.assertEqual(resp.status_code, 200)
            self.assertIn('<base href="/">', resp.text)
            self.assertIn('flet.webSocketEndpoint="/ws"', resp.text)

            with client.websocket_connect("/ws"):
                pass


class DockerfileHealthcheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        dockerfile_text = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
        match = re.search(
            r'HEALTHCHECK[^\n]*\\\s*\n\s*CMD\s+python\s+-c\s+"([^"]+)"',
            dockerfile_text,
        )
        if not match:
            raise AssertionError("Could not extract Python HEALTHCHECK command from Dockerfile")
        cls.healthcheck_code = match.group(1)

    def test_healthcheck_url_normalization_variants(self) -> None:
        cases = (
            ("", "8000", "http://127.0.0.1:8000/"),
            ("/", "8000", "http://127.0.0.1:8000/"),
            ("timezone", "8000", "http://127.0.0.1:8000/timezone/"),
            ("/timezone", "8000", "http://127.0.0.1:8000/timezone/"),
            ("/timezone/", "8000", "http://127.0.0.1:8000/timezone/"),
            ("/timezone", "9000", "http://127.0.0.1:9000/timezone/"),
            ("", "9000", "http://127.0.0.1:9000/"),
        )
        for app_path, port, expected_url in cases:
            with self.subTest(app_path=app_path, port=port):
                captured: list[tuple[str, float]] = []
                fake_resp = MagicMock(status=200)

                def fake_urlopen(url: str, timeout: float = 0) -> MagicMock:
                    captured.append((url, timeout))
                    return fake_resp

                env = {"FLET_WEB_APP_PATH": app_path, "PORT": port}
                with (
                    patch.dict(os.environ, env, clear=False),
                    patch("urllib.request.urlopen", side_effect=fake_urlopen),
                ):
                    exec(self.healthcheck_code, {})  # noqa: S102

                self.assertEqual(captured, [(expected_url, 3)])
                fake_resp.close.assert_called_once()

    def test_healthcheck_fails_on_error_http_status(self) -> None:
        fake_resp = MagicMock(status=503)
        with (
            patch.dict(os.environ, {"FLET_WEB_APP_PATH": "/timezone", "PORT": "8000"}, clear=False),
            patch("urllib.request.urlopen", return_value=fake_resp),
            self.assertRaises(AssertionError),
        ):
            exec(self.healthcheck_code, {})  # noqa: S102


if __name__ == "__main__":
    unittest.main()
