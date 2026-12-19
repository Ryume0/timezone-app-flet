"""Pure-Python timezone conversion, parsing, and formatting utilities."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

FALLBACK_TIMEZONE = "UTC"
DEFAULT_SOURCE_TIMEZONE = "America/New_York"
ALTERNATE_SOURCE_TIMEZONE = "UTC"

_TIME_24H_RE = re.compile(r"^\s*(\d{1,2})\s*[:.]\s*(\d{2})\s*$")
_TIME_COMPACT_RE = re.compile(r"^\s*(\d{3,4})\s*$")
_TIME_HOUR_ONLY_RE = re.compile(r"^\s*(\d{1,2})\s*$")
_TIME_12H_RE = re.compile(
    r"^\s*(\d{1,2})(?:\s*[:.]\s*(\d{2}))?\s*([ap])\.?m?\.?\s*$",
    re.IGNORECASE,
)

# Regions we keep in the searchable dropdown so legacy/POSIX aliases don't clutter it.
_PREFERRED_REGIONS = frozenset(
    {
        "Africa",
        "America",
        "Antarctica",
        "Arctic",
        "Asia",
        "Atlantic",
        "Australia",
        "Europe",
        "Indian",
        "Pacific",
    }
)


@dataclass(frozen=True, slots=True)
class TimezoneOption:
    """Display entry for a selectable IANA timezone."""

    key: str
    label: str
    offset_minutes: int


@dataclass(frozen=True, slots=True)
class ConversionResult:
    """Represents the same instant projected into a source and target timezone."""

    source_dt: datetime
    target_dt: datetime
    source_tz: str
    target_tz: str

    @property
    def day_delta(self) -> int:
        """Calendar day difference between target and source dates."""
        return (self.target_dt.date() - self.source_dt.date()).days

    @property
    def day_delta_label(self) -> str:
        """Human-readable day shift label (e.g. 'Same day', '+1 day', '-1 day')."""
        delta = self.day_delta
        if delta == 0:
            return "Same day"
        if delta == 1:
            return "+1 day"
        if delta == -1:
            return "-1 day"
        sign = "+" if delta > 0 else ""
        return f"{sign}{delta} days"

    @property
    def offset_diff_minutes(self) -> int:
        """Target UTC offset minus source UTC offset in minutes."""
        source_offset = self.source_dt.utcoffset() or timedelta(0)
        target_offset = self.target_dt.utcoffset() or timedelta(0)
        return int((target_offset - source_offset).total_seconds() // 60)

    @property
    def offset_diff_label(self) -> str:
        """Human-readable offset delta (e.g. '+6h', '-5h 30m', 'Same offset')."""
        diff = self.offset_diff_minutes
        if diff == 0:
            return "Same offset"
        sign = "+" if diff > 0 else "-"
        abs_minutes = abs(diff)
        hours, minutes = divmod(abs_minutes, 60)
        if minutes == 0:
            return f"{sign}{hours}h"
        if hours == 0:
            return f"{sign}{minutes}m"
        return f"{sign}{hours}h {minutes}m"


def is_valid_timezone(tz_name: str) -> bool:
    """Return True if tz_name resolves to a valid IANA timezone."""
    if not tz_name:
        return False
    try:
        ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return False
    return True


def _normalize_timezone_key(candidate: str) -> str | None:
    """Normalize a raw IANA timezone string and validate it."""
    cleaned = candidate.strip()
    if cleaned.startswith(":"):
        cleaned = cleaned[1:]
    for prefix in ("posix/", "right/"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
    if cleaned in {"Etc/UTC", "Etc/GMT", "GMT", "UTC0", "Z"}:
        return "UTC"
    return cleaned if is_valid_timezone(cleaned) else None


def detect_local_timezone() -> str:
    """Best-effort detection of the local IANA timezone name.

    Resolution order:
    1. ``DEFAULT_TIMEZONE`` environment variable (explicit app override)
    2. ``TZ`` environment variable (when set to an IANA key)
    3. ``/etc/timezone`` (Debian/Ubuntu)
    4. ``/etc/localtime`` symlink target under ``zoneinfo/`` (most Linux distros)
    5. Fallback to ``UTC``
    """
    for env_var in ("DEFAULT_TIMEZONE", "TZ"):
        normalized = _normalize_timezone_key(os.getenv(env_var, ""))
        if normalized is not None:
            return normalized

    etc_timezone = Path("/etc/timezone")
    try:
        if etc_timezone.is_file():
            normalized = _normalize_timezone_key(etc_timezone.read_text(encoding="utf-8"))
            if normalized is not None:
                return normalized
    except (OSError, UnicodeDecodeError):
        pass

    etc_localtime = Path("/etc/localtime")
    try:
        if etc_localtime.exists():
            resolved = str(etc_localtime.resolve())
            marker = "zoneinfo/"
            if marker in resolved:
                normalized = _normalize_timezone_key(
                    resolved.split(marker, maxsplit=1)[1]
                )
                if normalized is not None:
                    return normalized
    except OSError:
        pass

    return FALLBACK_TIMEZONE


def default_source_timezone(target_tz: str) -> str:
    """Choose a sensible default source timezone distinct from target_tz."""
    if target_tz != DEFAULT_SOURCE_TIMEZONE:
        return DEFAULT_SOURCE_TIMEZONE
    return ALTERNATE_SOURCE_TIMEZONE


def format_utc_offset(dt: datetime) -> str:
    """Format a timezone-aware datetime's UTC offset as 'UTC+01:00' or 'UTC-05:00'."""
    offset = dt.utcoffset() or timedelta(0)
    total_minutes = int(offset.total_seconds() // 60)
    sign = "+" if total_minutes >= 0 else "-"
    hours, minutes = divmod(abs(total_minutes), 60)
    return f"UTC{sign}{hours:02d}:{minutes:02d}"


def format_timezone_badge(dt: datetime) -> str:
    """Format short zone metadata such as 'CET · UTC+01:00' or 'UTC+00:00'."""
    offset_text = format_utc_offset(dt)
    abbr = (dt.tzname() or "").strip()
    if not abbr or abbr.startswith(("+", "-")) or abbr == "UTC":
        return offset_text
    return f"{abbr} · {offset_text}"


def format_time(value: datetime | time, *, use_24h: bool = True) -> str:
    """Format a time or datetime for display."""
    if use_24h:
        return value.strftime("%H:%M")
    hour = value.hour % 12 or 12
    suffix = "AM" if value.hour < 12 else "PM"
    return f"{hour:02d}:{value.minute:02d} {suffix}"


def format_date(dt: datetime) -> str:
    """Format a datetime's calendar date concisely (e.g. 'Fri, 18 Dec 2026')."""
    return dt.strftime("%a, %d %b %Y")


@lru_cache(maxsize=64)
def _list_timezone_options_for_utc_hour(
    year: int,
    month: int,
    day: int,
    hour: int,
) -> tuple[TimezoneOption, ...]:
    """Compute and cache IANA timezone options for a given UTC hour."""
    ref_utc = datetime(year, month, day, hour, 0, tzinfo=timezone.utc)
    options: list[TimezoneOption] = []

    for tz_key in available_timezones():
        if tz_key != "UTC":
            region, sep, _rest = tz_key.partition("/")
            if not sep or region not in _PREFERRED_REGIONS:
                continue

        zone = ZoneInfo(tz_key)
        local_dt = ref_utc.astimezone(zone)
        offset = local_dt.utcoffset() or timedelta(0)
        offset_minutes = int(offset.total_seconds() // 60)
        display_name = tz_key.replace("_", " ")
        label = f"{display_name} ({format_utc_offset(local_dt)})"
        options.append(
            TimezoneOption(
                key=tz_key,
                label=label,
                offset_minutes=offset_minutes,
            )
        )

    options.sort(key=lambda item: (item.key != "UTC", item.key))
    return tuple(options)


def list_timezone_options(
    reference: datetime | None = None,
    *,
    include_keys: tuple[str, ...] = (),
) -> list[TimezoneOption]:
    """Return a clean, sorted list of IANA timezone options with live UTC offsets."""
    ref_utc = (reference or datetime.now(timezone.utc)).astimezone(timezone.utc)
    options = list(
        _list_timezone_options_for_utc_hour(
            ref_utc.year,
            ref_utc.month,
            ref_utc.day,
            ref_utc.hour,
        )
    )
    if include_keys:
        existing = {opt.key for opt in options}
        added = False
        for tz_key in include_keys:
            if tz_key and tz_key not in existing and is_valid_timezone(tz_key):
                local_dt = ref_utc.astimezone(ZoneInfo(tz_key))
                offset = local_dt.utcoffset() or timedelta(0)
                options.append(
                    TimezoneOption(
                        key=tz_key,
                        label=f"{tz_key.replace('_', ' ')} ({format_utc_offset(local_dt)})",
                        offset_minutes=int(offset.total_seconds() // 60),
                    )
                )
                existing.add(tz_key)
                added = True
        if added:
            options.sort(key=lambda item: (item.key != "UTC", item.key))
    return options


_PARTIAL_TIME_PREFIX_RE = re.compile(
    r"^\s*(?:\d{1,2}\s*[:.]\s*\d?|\d{1,2}(?:\s*[:.]\s*\d{2})?\s*[ap]\.?)\s*$",
    re.IGNORECASE,
)


def is_partial_time_input(raw: str) -> bool:
    """Return True for incomplete typing prefixes like ``14:`` or ``14:3``."""
    return bool(_PARTIAL_TIME_PREFIX_RE.match(raw))


def parse_time_input(raw: str) -> time | None:
    """Parse flexible user time input into a ``datetime.time`` object.

    Accepted formats:
    - 24-hour with colon or dot: ``14:30``, ``9:05``, ``14.30``
    - 12-hour with AM/PM: ``2:30 PM``, ``9am``, ``12:00 am``, ``11.45pm``
    - Compact 3-4 digits: ``930`` -> ``09:30``, ``1430`` -> ``14:30``
    - Bare hour: ``9`` -> ``09:00``, ``14`` -> ``14:00``

    Returns ``None`` if the string cannot be interpreted as a valid time.
    """
    text = raw.strip()
    if not text:
        return None

    match_12h = _TIME_12H_RE.match(text)
    if match_12h:
        hour = int(match_12h.group(1))
        minute = int(match_12h.group(2) or 0)
        period = match_12h.group(3).lower()
        if not (1 <= hour <= 12 and 0 <= minute <= 59):
            return None
        if period == "a":
            hour = 0 if hour == 12 else hour
        else:
            hour = 12 if hour == 12 else hour + 12
        return time(hour=hour, minute=minute)

    match_24h = _TIME_24H_RE.match(text)
    if match_24h:
        hour = int(match_24h.group(1))
        minute = int(match_24h.group(2))
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return time(hour=hour, minute=minute)
        return None

    match_compact = _TIME_COMPACT_RE.match(text)
    if match_compact:
        digits = match_compact.group(1)
        hour = int(digits[:-2])
        minute = int(digits[-2:])
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return time(hour=hour, minute=minute)
        return None

    match_hour = _TIME_HOUR_ONLY_RE.match(text)
    if match_hour:
        hour = int(match_hour.group(1))
        if 0 <= hour <= 23:
            return time(hour=hour, minute=0)
        return None

    return None


def make_aware_datetime(
    on_date: date,
    wall_time: time,
    tz_name: str,
) -> datetime:
    """Create a normalized timezone-aware datetime from a local date and wall time.

    Round-tripping through UTC ensures non-existent DST spring-forward gap times
    resolve to a real instant with consistent wall time and UTC offset.
    """
    zone = ZoneInfo(tz_name)
    raw = datetime(
        year=on_date.year,
        month=on_date.month,
        day=on_date.day,
        hour=wall_time.hour,
        minute=wall_time.minute,
        second=0,
        tzinfo=zone,
    )
    return raw.astimezone(timezone.utc).astimezone(zone)


def build_conversion(
    instant: datetime,
    source_tz: str,
    target_tz: str,
) -> ConversionResult:
    """Project an aware datetime instant into both source and target timezones."""
    if instant.tzinfo is None:
        raise ValueError("instant must be timezone-aware")

    source_dt = instant.astimezone(ZoneInfo(source_tz))
    target_dt = instant.astimezone(ZoneInfo(target_tz))
    return ConversionResult(
        source_dt=source_dt,
        target_dt=target_dt,
        source_tz=source_tz,
        target_tz=target_tz,
    )


def convert_time(
    wall_time: time,
    on_date: date,
    from_tz: str,
    to_tz: str,
) -> ConversionResult:
    """Convert a wall-clock time on ``on_date`` from ``from_tz`` to ``to_tz``."""
    instant = make_aware_datetime(on_date=on_date, wall_time=wall_time, tz_name=from_tz)
    return build_conversion(instant=instant, source_tz=from_tz, target_tz=to_tz)


def shift_instant(instant: datetime, delta_minutes: int) -> datetime:
    """Shift an aware datetime by ``delta_minutes`` cleanly via UTC arithmetic."""
    if instant.tzinfo is None:
        raise ValueError("instant must be timezone-aware")
    utc_shifted = instant.astimezone(timezone.utc) + timedelta(minutes=delta_minutes)
    return utc_shifted.astimezone(instant.tzinfo)
