"""P1-03: IANA time-zone resolution (zoneinfo + tzdata).

The expected Asia/Kolkata historical offsets below are what the IANA database (tzdata)
actually contains; they were verified, not assumed. Note that IANA's war-time (+06:30) periods
are 1941-10-01 .. 1942-05-15 and 1942-09-01 .. 1945-10-15, with a return to +05:30 in between,
which is more detailed than DESIGN.md 3.6 ("1942-45 war-time +06:30"). The verified pre-1955
city override table is a separate task (P1-04/P1-05) and is not applied here.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

import pytest

from chart_engine.timezones import DEFAULT_TZ, TimeResolutionError, format_utc_offset, resolve_local_time


@pytest.mark.parametrize(
    ("local", "offset"),
    [
        ("2000-01-01 12:00", "+05:30"),
        ("1990-07-15 06:45", "+05:30"),
        ("1960-03-01 12:00", "+05:30"),
        # IANA "MMT" Madras Mean Time 1870 .. 1906-01-01, "HMT" 1854-06-28 .. 1870
        ("1900-01-01 12:00", "+05:21:10"),
        ("1860-01-01 12:00", "+05:53:20"),
        ("1906-01-01 12:00", "+05:30"),
        # War time per IANA
        ("1941-09-30 12:00", "+05:30"),
        ("1941-10-15 12:00", "+06:30"),
        ("1942-05-14 12:00", "+06:30"),
        ("1942-06-15 12:00", "+05:30"),  # IANA gap: back to IST 1942-05-15 .. 1942-09-01
        ("1942-08-31 12:00", "+05:30"),
        ("1942-09-02 12:00", "+06:30"),
        ("1943-06-01 12:00", "+06:30"),
        ("1944-12-31 23:59", "+06:30"),
        ("1945-10-14 12:00", "+06:30"),
        ("1945-10-16 12:00", "+05:30"),
    ],
)
def test_asia_kolkata_offsets(local: str, offset: str) -> None:
    dt = datetime.strptime(local, "%Y-%m-%d %H:%M")
    resolved = resolve_local_time(dt.date(), dt.time())
    assert resolved.tz_name == DEFAULT_TZ == "Asia/Kolkata"
    assert resolved.utc_offset_str == offset
    assert resolved.offset_source == "iana"
    # UTC instant = local wall time - offset
    assert resolved.utc.replace(tzinfo=None) == dt - resolved.utc_offset
    assert resolved.utc.tzinfo == timezone.utc


def test_utc_instant_example() -> None:
    resolved = resolve_local_time(date(2010, 6, 15), time(9, 3))
    assert resolved.utc == datetime(2010, 6, 15, 3, 33, tzinfo=timezone.utc)
    war = resolve_local_time(date(1943, 6, 1), time(12, 0))
    assert war.utc == datetime(1943, 6, 1, 5, 30, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("tz", "local", "offset"),
    [
        ("America/New_York", "2021-07-04 12:00", "-04:00"),
        ("America/New_York", "2021-01-04 12:00", "-05:00"),
        ("Europe/London", "2021-07-04 12:00", "+01:00"),
        ("Asia/Kathmandu", "2000-01-01 12:00", "+05:45"),
        ("Asia/Dubai", "2000-01-01 12:00", "+04:00"),
        ("UTC", "2000-01-01 12:00", "+00:00"),
    ],
)
def test_other_zones(tz: str, local: str, offset: str) -> None:
    dt = datetime.strptime(local, "%Y-%m-%d %H:%M")
    assert resolve_local_time(dt.date(), dt.time(), tz).utc_offset_str == offset


def test_nonexistent_local_time_rejected() -> None:
    with pytest.raises(TimeResolutionError, match="does not exist"):
        resolve_local_time(date(2021, 3, 14), time(2, 30), "America/New_York")


def test_ambiguous_local_time_rejected() -> None:
    with pytest.raises(TimeResolutionError, match="ambiguous"):
        resolve_local_time(date(2021, 11, 7), time(1, 30), "America/New_York")


@pytest.mark.parametrize("tz", ["Not/AZone", "../etc/passwd", ""])
def test_unknown_zone_rejected_without_birth_data_in_message(tz: str) -> None:
    with pytest.raises(TimeResolutionError) as info:
        resolve_local_time(date(2010, 6, 15), time(9, 3), tz)
    message = str(info.value)
    assert "2010" not in message and "09:03" not in message


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(19800, "+05:30"), (23400, "+06:30"), (21200, "+05:53:20"), (17460, "+04:51"), (0, "+00:00"), (-16200, "-04:30"), (-3725, "-01:02:05")],
)
def test_format_utc_offset(seconds: int, text: str) -> None:
    assert format_utc_offset(timedelta(seconds=seconds)) == text
