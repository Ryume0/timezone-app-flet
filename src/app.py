"""Main Flet application controller and page layout."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import flet as ft

from components import TimezonePanel
from timezone_service import (
    build_conversion,
    default_source_timezone,
    detect_local_timezone,
    format_date,
    is_partial_time_input,
    list_timezone_options,
    make_aware_datetime,
    parse_time_input,
    shift_instant,
)


class TimezoneConverterApp:
    """Manages bidirectional timezone conversion state and renders the Flet page."""

    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self._use_24h: bool = True
        self._target_tz: str = detect_local_timezone()
        self._source_tz: str = default_source_timezone(self._target_tz)
        self._instant: datetime = datetime.now(timezone.utc).replace(
            second=0, microsecond=0
        )
        self._tz_options = list_timezone_options(
            self._instant,
            include_keys=(self._source_tz, self._target_tz),
        )

        self._configure_page()
        self._build_controls()
        self._render_state()

    def _configure_page(self) -> None:
        self.page.title = "Timezone Converter"
        self.page.theme = ft.Theme(color_scheme_seed=ft.Colors.INDIGO)
        self.page.dark_theme = ft.Theme(color_scheme_seed=ft.Colors.INDIGO)
        self.page.theme_mode = ft.ThemeMode.SYSTEM
        self.page.scroll = ft.ScrollMode.AUTO
        self.page.padding = ft.Padding.symmetric(horizontal=20, vertical=24)
        self.page.horizontal_alignment = ft.CrossAxisAlignment.CENTER

    def _build_controls(self) -> None:
        self._date_button = ft.OutlinedButton(
            content="",
            icon=ft.Icons.CALENDAR_TODAY,
            tooltip="Change reference date (affects daylight saving time)",
            on_click=self._handle_open_date_picker,
        )
        self._now_button = ft.FilledTonalButton(
            content="Now",
            icon=ft.Icons.TODAY,
            tooltip="Reset both sides to the current time",
            on_click=self._handle_reset_now,
        )
        self._format_button = ft.OutlinedButton(
            content="24h",
            tooltip="Toggle 24-hour / 12-hour clock format",
            on_click=self._handle_toggle_format,
        )
        self._theme_button = ft.IconButton(
            icon=(
                ft.Icons.LIGHT_MODE_OUTLINED
                if self._is_dark_mode()
                else ft.Icons.DARK_MODE_OUTLINED
            ),
            tooltip="Toggle light / dark theme",
            on_click=self._handle_toggle_theme,
        )
        self.page.on_platform_brightness_change = self._handle_platform_brightness_change

        self._offset_summary = ft.Text(
            value="",
            size=13,
            weight=ft.FontWeight.W_600,
            color=ft.Colors.ON_PRIMARY_CONTAINER,
        )
        self._offset_pill = ft.Container(
            content=self._offset_summary,
            bgcolor=ft.Colors.PRIMARY_CONTAINER,
            border_radius=ft.BorderRadius.all(20),
            padding=ft.Padding.symmetric(horizontal=14, vertical=6),
        )

        self._source_panel = TimezonePanel(
            eyebrow="From",
            title="Specified Timezone",
            timezone_options=self._tz_options,
            initial_tz=self._source_tz,
            emphasized=False,
            on_timezone_change=self._handle_source_tz_change,
            on_time_text_change=self._handle_source_text_change,
            on_time_text_commit=self._handle_commit_inputs,
            on_pick_time=self._handle_source_time_pick,
            on_nudge_minutes=self._handle_nudge_minutes,
        )

        self._target_panel = TimezonePanel(
            eyebrow="To",
            title="Your Timezone",
            timezone_options=self._tz_options,
            initial_tz=self._target_tz,
            emphasized=True,
            on_timezone_change=self._handle_target_tz_change,
            on_time_text_change=self._handle_target_text_change,
            on_time_text_commit=self._handle_commit_inputs,
            on_pick_time=self._handle_target_time_pick,
            on_nudge_minutes=self._handle_nudge_minutes,
        )

        self._swap_button = ft.IconButton(
            icon=ft.Icons.SWAP_HORIZ,
            tooltip="Swap timezones",
            on_click=self._handle_swap,
            icon_size=26,
        )

        top_bar = ft.Row(
            controls=[
                ft.Column(
                    controls=[
                        ft.Text(
                            "Timezone Converter",
                            size=26,
                            weight=ft.FontWeight.BOLD,
                        ),
                        ft.Text(
                            "Enter a time on either side for instant bidirectional conversion.",
                            size=13,
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                    ],
                    spacing=2,
                ),
                ft.Row(
                    controls=[
                        self._date_button,
                        self._now_button,
                        self._format_button,
                        self._theme_button,
                    ],
                    spacing=8,
                    wrap=True,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=True,
        )

        center_controls = ft.Column(
            controls=[self._swap_button, self._offset_pill],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=8,
        )

        panels_grid = ft.ResponsiveRow(
            controls=[
                ft.Container(
                    content=self._source_panel,
                    col={"xs": 12, "lg": 5},
                ),
                ft.Container(
                    content=center_controls,
                    alignment=ft.Alignment.CENTER,
                    padding=ft.Padding.symmetric(vertical=4),
                    col={"xs": 12, "lg": 2},
                ),
                ft.Container(
                    content=self._target_panel,
                    col={"xs": 12, "lg": 5},
                ),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
            run_spacing=12,
        )

        layout = ft.Container(
            max_width=1060,
            content=ft.Column(
                controls=[
                    top_bar,
                    ft.Container(height=16),
                    panels_grid,
                ],
                spacing=8,
            ),
        )

        self.page.add(layout)

    def _render_state(
        self,
        *,
        update_source_input: bool = True,
        update_target_input: bool = True,
    ) -> None:
        result = build_conversion(
            instant=self._instant,
            source_tz=self._source_tz,
            target_tz=self._target_tz,
        )
        self._source_panel.sync(
            dt=result.source_dt,
            tz_key=self._source_tz,
            use_24h=self._use_24h,
            day_delta_label=None,
            update_input=update_source_input,
        )
        self._target_panel.sync(
            dt=result.target_dt,
            tz_key=self._target_tz,
            use_24h=self._use_24h,
            day_delta_label=result.day_delta_label,
            update_input=update_target_input,
        )
        self._offset_summary.value = result.offset_diff_label
        self._date_button.content = format_date(result.source_dt)
        self._format_button.content = "24h" if self._use_24h else "12h"
        self.page.update()

    def _refresh_dropdown_offsets(self) -> None:
        self._tz_options = list_timezone_options(
            self._instant,
            include_keys=(self._source_tz, self._target_tz),
        )
        self._source_panel.refresh_timezone_options(self._tz_options, self._source_tz)
        self._target_panel.refresh_timezone_options(self._tz_options, self._target_tz)

    def _handle_source_tz_change(self, new_tz: str) -> None:
        """Keep the source wall-clock time fixed and recompute the target time."""
        current_source = self._instant.astimezone(ZoneInfo(self._source_tz))
        self._source_tz = new_tz
        self._instant = make_aware_datetime(
            on_date=current_source.date(),
            wall_time=current_source.time(),
            tz_name=self._source_tz,
        )
        self._render_state()

    def _handle_target_tz_change(self, new_tz: str) -> None:
        """Keep the current instant fixed and project it into the new target zone."""
        self._target_tz = new_tz
        self._render_state()

    def _handle_source_text_change(self, raw: str) -> None:
        parsed = parse_time_input(raw)
        if parsed is None:
            show_error = bool(raw.strip()) and not is_partial_time_input(raw)
            self._source_panel.set_input_error(
                "Use HH:MM or 2:30 PM" if show_error else None
            )
            self.page.update()
            return

        source_date = self._instant.astimezone(ZoneInfo(self._source_tz)).date()
        self._instant = make_aware_datetime(
            on_date=source_date,
            wall_time=parsed,
            tz_name=self._source_tz,
        )
        self._render_state(update_source_input=False, update_target_input=True)

    def _handle_target_text_change(self, raw: str) -> None:
        parsed = parse_time_input(raw)
        if parsed is None:
            show_error = bool(raw.strip()) and not is_partial_time_input(raw)
            self._target_panel.set_input_error(
                "Use HH:MM or 2:30 PM" if show_error else None
            )
            self.page.update()
            return

        target_date = self._instant.astimezone(ZoneInfo(self._target_tz)).date()
        self._instant = make_aware_datetime(
            on_date=target_date,
            wall_time=parsed,
            tz_name=self._target_tz,
        )
        self._render_state(update_source_input=True, update_target_input=False)

    def _handle_commit_inputs(self) -> None:
        """Normalize both text fields to the canonical time format on submit/blur."""
        self._render_state(update_source_input=True, update_target_input=True)

    def _handle_source_time_pick(self, picked: time) -> None:
        source_date = self._instant.astimezone(ZoneInfo(self._source_tz)).date()
        self._instant = make_aware_datetime(
            on_date=source_date,
            wall_time=picked,
            tz_name=self._source_tz,
        )
        self._render_state()

    def _handle_target_time_pick(self, picked: time) -> None:
        target_date = self._instant.astimezone(ZoneInfo(self._target_tz)).date()
        self._instant = make_aware_datetime(
            on_date=target_date,
            wall_time=picked,
            tz_name=self._target_tz,
        )
        self._render_state()

    def _handle_nudge_minutes(self, delta_minutes: int) -> None:
        self._instant = shift_instant(self._instant, delta_minutes)
        self._render_state()

    def _handle_swap(self, _: ft.ControlEvent) -> None:
        self._source_tz, self._target_tz = self._target_tz, self._source_tz
        self._render_state()

    def _handle_reset_now(self, _: ft.ControlEvent) -> None:
        self._instant = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        self._refresh_dropdown_offsets()
        self._render_state()

    def _handle_toggle_format(self, _: ft.ControlEvent) -> None:
        self._use_24h = not self._use_24h
        self._render_state()

    def _is_dark_mode(self) -> bool:
        if self.page.theme_mode == ft.ThemeMode.DARK:
            return True
        if self.page.theme_mode == ft.ThemeMode.LIGHT:
            return False
        return getattr(self.page, "platform_brightness", None) == ft.Brightness.DARK

    def _handle_platform_brightness_change(self, _: ft.Event[ft.Page]) -> None:
        if self.page.theme_mode == ft.ThemeMode.SYSTEM:
            self._theme_button.icon = (
                ft.Icons.LIGHT_MODE_OUTLINED
                if self._is_dark_mode()
                else ft.Icons.DARK_MODE_OUTLINED
            )
            self.page.update()

    def _handle_toggle_theme(self, _: ft.Event[ft.IconButton]) -> None:
        if self._is_dark_mode():
            self.page.theme_mode = ft.ThemeMode.LIGHT
            self._theme_button.icon = ft.Icons.DARK_MODE_OUTLINED
        else:
            self.page.theme_mode = ft.ThemeMode.DARK
            self._theme_button.icon = ft.Icons.LIGHT_MODE_OUTLINED
        self.page.update()

    def _handle_open_date_picker(self, _: ft.Event[ft.OutlinedButton]) -> None:
        source_dt = self._instant.astimezone(ZoneInfo(self._source_tz))

        def on_date_change(e: ft.Event[ft.DatePicker]) -> None:
            picked = e.control.value
            if isinstance(picked, datetime):
                # Flet 1.x encodes client-local midnight in UTC, which shifts UTC+ clients
                # back by one day (e.g. 2026-12-19 00:00 CET -> 2026-12-18 23:00 UTC).
                if picked.tzinfo is not None:
                    picked_date = (
                        picked.astimezone(timezone.utc) + timedelta(hours=12)
                    ).date()
                else:
                    picked_date = picked.date()
            elif isinstance(picked, date):
                picked_date = picked
            else:
                return

            self._instant = make_aware_datetime(
                on_date=picked_date,
                wall_time=source_dt.time(),
                tz_name=self._source_tz,
            )
            self._refresh_dropdown_offsets()
            self._render_state()

        picker = ft.DatePicker(
            value=source_dt.date(),
            first_date=date(2000, 1, 1),
            last_date=date(2100, 12, 31),
            on_change=on_date_change,
        )
        self.page.show_dialog(picker)


def main(page: ft.Page) -> None:
    """Flet page entry point."""
    TimezoneConverterApp(page)
