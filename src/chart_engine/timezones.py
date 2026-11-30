"""Local civil birth time -> UTC instant, using the IANA tz database (zoneinfo + tzdata).

DESIGN.md 3.6: resolve the offset with IANA and always return the resolved UTC offset so the
user can check it. The verified pre-1955 city override table (Bombay / Calcutta time, ...) is a
separate task (P1-04/P1-05) and is NOT applied here.

Privacy: error messages never contain the birth date or time.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_TZ = "Asia/Kolkata"


class TimeResolutionError(ValueError):
    """The local time cannot be resolved unambiguously in the given zone."""


@dataclass(frozen=True)
class ResolvedTime:
    tz_name: str
    local: datetime  # aware, in tz_name
    utc: datetime  # aware, UTC
    utc_offset: timedelta
    offset_source: str = "iana"

    @property
    def utc_offset_str(self) -> str:
        return format_utc_offset(self.utc_offset)


def format_utc_offset(offset: timedelta) -> str:
    """``+05:30``, ``-03:00``; seconds only when non-zero, e.g. ``+05:53:20``."""
    total = int(offset.total_seconds())
    if total != offset.total_seconds():
        raise ValueError("sub-second UTC offsets are not supported")
    sign = "-" if total < 0 else "+"
    total = abs(total)
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    text = f"{sign}{hours:02d}:{minutes:02d}"
    return f"{text}:{seconds:02d}" if seconds else text


def load_zone(tz_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise TimeResolutionError("unknown IANA time zone") from None


def resolve_local_time(local_date: date, local_time: time, tz_name: str = DEFAULT_TZ) -> ResolvedTime:
    """Resolve a wall-clock birth time in ``tz_name`` to a UTC instant.

    Raises ``TimeResolutionError`` for an unknown zone, or for a local time that does not
    exist (clock moved forward) or occurs twice (clock moved back) in that zone; we never
    guess which instant was meant.
    """
    zone = load_zone(tz_name)
    naive = datetime.combine(local_date, local_time.replace(tzinfo=None))
    first = naive.replace(tzinfo=zone, fold=0)
    second = naive.replace(tzinfo=zone, fold=1)

    def exists(aware: datetime) -> bool:
        return aware.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) == naive

    if first.utcoffset() != second.utcoffset():
        if exists(first) and exists(second):
            raise TimeResolutionError("local time is ambiguous in this time zone (clock was set back)")
        if not exists(first) and not exists(second):
            raise TimeResolutionError("local time does not exist in this time zone (clock was set forward)")
    offset = first.utcoffset()
    assert offset is not None
    return ResolvedTime(
        tz_name=tz_name,
        local=first,
        utc=first.astimezone(timezone.utc),
        utc_offset=offset,
    )
