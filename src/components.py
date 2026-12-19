"""Reusable Flet UI components for the timezone converter."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, time

import flet as ft

from timezone_service import (
    TimezoneOption,
    format_date,
    format_time,
    format_timezone_badge,
)


class TimezonePanel(ft.Container):
    """Interactive card for viewing and adjusting a time in a specific timezone."""

    def __init__(
        self,
        *,
        eyebrow: str,
        title: str,
        timezone_options: list[TimezoneOption],
        initial_tz: str,
        emphasized: bool = False,
        on_timezone_change: Callable[[str], None],
        on_time_text_change: Callable[[str], None],
        on_time_text_commit: Callable[[], None],
        on_pick_time: Callable[[time], None],
        on_nudge_minutes: Callable[[int], None],
    ) -> None:
        self._tz_labels: dict[str, str] = {opt.key: opt.label for opt in timezone_options}
        self._on_timezone_change = on_timezone_change
        self._on_time_text_change = on_time_text_change
        self._on_time_text_commit = on_time_text_commit
        self._on_pick_time = on_pick_time
        self._on_nudge_minutes = on_nudge_minutes
        self._current_time: time = time(12, 0)
        self._use_24h: bool = True

        self._zone_badge = ft.Text(
            value="",
            size=12,
            weight=ft.FontWeight.W_600,
            color=ft.Colors.ON_SECONDARY_CONTAINER,
        )
        self._zone_badge_chip = ft.Container(
            content=self._zone_badge,
            bgcolor=ft.Colors.SECONDARY_CONTAINER,
            border_radius=ft.BorderRadius.all(20),
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
        )

        self._clock_text = ft.Text(
            value="12:00",
            size=44,
            weight=ft.FontWeight.BOLD,
            color=ft.Colors.PRIMARY if emphasized else None,
        )
        self._date_text = ft.Text(
            value="",
            size=14,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self._day_delta_text = ft.Text(
            value="",
            size=12,
            weight=ft.FontWeight.W_600,
            color=ft.Colors.ON_TERTIARY_CONTAINER,
        )
        self._day_delta_badge = ft.Container(
            content=self._day_delta_text,
            bgcolor=ft.Colors.TERTIARY_CONTAINER,
            border_radius=ft.BorderRadius.all(16),
            padding=ft.Padding.symmetric(horizontal=10, vertical=3),
            visible=False,
        )

        self._time_input = ft.TextField(
            label="Time",
            hint_text="e.g. 14:30 or 2:30 PM",
            value="12:00",
            expand=True,
            dense=True,
            prefix_icon=ft.Icons.SCHEDULE,
            on_change=self._handle_time_input_change,
            on_submit=lambda _: self._on_time_text_commit(),
            on_blur=lambda _: self._on_time_text_commit(),
        )
        self._picker_button = ft.IconButton(
            icon=ft.Icons.ACCESS_TIME,
            tooltip="Open clock picker",
            on_click=self._handle_open_picker,
        )

        self._tz_dropdown = ft.Dropdown(
            label="Timezone",
            value=initial_tz,
            text=self._tz_labels.get(initial_tz, initial_tz),
            options=[
                ft.DropdownOption(key=opt.key, text=opt.label)
                for opt in timezone_options
            ],
            enable_filter=False,
            enable_search=True,
            editable=True,
            menu_height=320,
            leading_icon=ft.Icons.PUBLIC,
            expand=True,
            on_select=self._handle_timezone_select,
        )

        nudge_row = ft.Row(
            controls=[
                self._make_nudge_button("-1h", -60),
                self._make_nudge_button("-15m", -15),
                self._make_nudge_button("+15m", 15),
                self._make_nudge_button("+1h", 60),
            ],
            spacing=8,
            wrap=True,
        )

        header_row = ft.Row(
            controls=[
                ft.Column(
                    controls=[
                        ft.Text(
                            eyebrow.upper(),
                            size=11,
                            weight=ft.FontWeight.W_600,
                            color=ft.Colors.PRIMARY if emphasized else ft.Colors.ON_SURFACE_VARIANT,
                        ),
                        ft.Text(
                            title,
                            size=18,
                            weight=ft.FontWeight.W_600,
                        ),
                    ],
                    spacing=2,
                ),
                self._zone_badge_chip,
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=True,
        )

        date_row = ft.Row(
            controls=[self._date_text, self._day_delta_badge],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=True,
        )

        time_input_row = ft.Row(
            controls=[self._time_input, self._picker_button],
            spacing=4,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        tz_dropdown_row = ft.Row(
            controls=[self._tz_dropdown],
        )

        content = ft.Column(
            controls=[
                header_row,
                ft.Container(height=4),
                self._clock_text,
                date_row,
                ft.Divider(height=20, color=ft.Colors.OUTLINE_VARIANT),
                time_input_row,
                nudge_row,
                ft.Container(height=4),
                tz_dropdown_row,
            ],
            spacing=10,
            tight=True,
        )

        border_color = ft.Colors.PRIMARY if emphasized else ft.Colors.OUTLINE_VARIANT
        super().__init__(
            content=content,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border=ft.Border.all(1.5 if emphasized else 1, border_color),
            border_radius=ft.BorderRadius.all(16),
            padding=ft.Padding.all(24),
        )

    def _make_nudge_button(self, label: str, delta_minutes: int) -> ft.OutlinedButton:
        return ft.OutlinedButton(
            content=label,
            on_click=lambda _: self._on_nudge_minutes(delta_minutes),
        )

    def _handle_time_input_change(self, e: ft.Event[ft.TextField]) -> None:
        self._on_time_text_change(e.control.value or "")

    def _handle_timezone_select(self, e: ft.Event[ft.Dropdown]) -> None:
        selected = e.control.value
        if selected and selected in self._tz_labels:
            self._on_timezone_change(selected)

    def _handle_open_picker(self, _: ft.Event[ft.IconButton]) -> None:
        if self.page is None:
            return

        def on_change(e: ft.Event[ft.TimePicker]) -> None:
            picked = e.control.value
            if isinstance(picked, time):
                self._on_pick_time(picked)

        picker = ft.TimePicker(
            value=self._current_time,
            hour_format=(
                ft.TimePickerHourFormat.H24
                if self._use_24h
                else ft.TimePickerHourFormat.H12
            ),
            on_change=on_change,
        )
        self.page.show_dialog(picker)

    def sync(
        self,
        *,
        dt: datetime,
        tz_key: str,
        use_24h: bool,
        day_delta_label: str | None = None,
        update_input: bool = True,
        clear_error: bool = True,
    ) -> None:
        """Update displayed clock, date, badge, timezone, and optionally text input."""
        self._current_time = dt.time().replace(second=0, microsecond=0)
        self._use_24h = use_24h

        formatted_time = format_time(dt, use_24h=use_24h)
        self._clock_text.value = formatted_time
        self._date_text.value = format_date(dt)
        self._zone_badge.value = format_timezone_badge(dt)

        show_delta = bool(day_delta_label and day_delta_label != "Same day")
        self._day_delta_badge.visible = show_delta
        if show_delta and day_delta_label:
            self._day_delta_text.value = day_delta_label

        self._tz_dropdown.value = tz_key
        if tz_key in self._tz_labels:
            self._tz_dropdown.text = self._tz_labels[tz_key]

        if update_input:
            self._time_input.value = formatted_time
        if clear_error:
            self._time_input.error = None

    def set_input_error(self, message: str | None) -> None:
        """Show or clear an inline validation hint on the time field."""
        self._time_input.error = message

    def refresh_timezone_options(
        self,
        timezone_options: list[TimezoneOption],
        selected_tz: str,
    ) -> None:
        """Refresh UTC offset labels in the dropdown (e.g. when reference date changes)."""
        self._tz_labels = {opt.key: opt.label for opt in timezone_options}
        self._tz_dropdown.options = [
            ft.DropdownOption(key=opt.key, text=opt.label)
            for opt in timezone_options
        ]
        self._tz_dropdown.value = selected_tz
        if selected_tz in self._tz_labels:
            self._tz_dropdown.text = self._tz_labels[selected_tz]
