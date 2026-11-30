"""P1-08: Lagna sensitivity +/-15 minutes (DESIGN.md 9.11 #2). All birth data are FAKE."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from chart_engine.chart import build_chart_facts
from chart_engine.config import NodeType
from chart_engine.ephemeris import sidereal_ascendant
from chart_engine.houses import sign_index
from chart_engine.models import ChartRequest
from chart_engine.sensitivity import WINDOW_MINUTES, lagna_sensitivity
from chart_engine.timezones import resolve_local_time

from conftest import FAKE_LAT, FAKE_LON

IST = ZoneInfo("Asia/Kolkata")


def _utc(local: str, day: date = date(2010, 6, 15)) -> datetime:
    hh, mm = (int(x) for x in local.split(":"))
    return resolve_local_time(day, time(hh, mm)).utc


def _sign_at(t: datetime) -> int:
    return sign_index(sidereal_ascendant(t, FAKE_LAT, FAKE_LON))


def test_window_is_15_minutes() -> None:
    assert WINDOW_MINUTES == 15


def test_mid_sign_time_is_not_sensitive() -> None:
    result = lagna_sensitivity(_utc("09:03"), FAKE_LAT, FAKE_LON)
    assert not result.lagna_changes_within_window
    candidates = result.candidates(IST)
    assert candidates == [{"sign_index": 4, "from_local": "08:48:00", "to_local": "09:18:00", "share_of_window": 1.0}]


def test_time_near_boundary_reports_both_signs() -> None:
    # On the fake date/place the Lagna moves from Gemini (3) to Cancer (4) shortly before 07:55.
    result = lagna_sensitivity(_utc("07:50"), FAKE_LAT, FAKE_LON)
    assert result.lagna_changes_within_window
    assert [s.sign_index for s in result.segments] == [3, 4]
    boundary = result.segments[1].start_utc
    assert result.segments[0].end_utc == boundary
    # The boundary is located to the second.
    assert _sign_at(boundary - timedelta(seconds=1)) == 3
    assert _sign_at(boundary) == 4
    candidates = result.candidates(IST)
    assert candidates[0]["from_local"] == "07:35:00"
    assert candidates[-1]["to_local"] == "08:05:00"
    assert candidates[0]["to_local"] == candidates[1]["from_local"]
    assert sum(c["share_of_window"] for c in candidates) == pytest.approx(1.0)


def test_exact_edges_of_the_window() -> None:
    boundary = lagna_sensitivity(_utc("07:50"), FAKE_LAT, FAKE_LON).segments[1].start_utc
    whole_minute = boundary.replace(second=0, microsecond=0)
    assert boundary > whole_minute  # boundary falls inside a minute on this fake date
    # Change 15 min + a few seconds after birth: outside the window.
    assert not lagna_sensitivity(whole_minute - timedelta(minutes=16), FAKE_LAT, FAKE_LON).lagna_changes_within_window
    # Change less than 15 min after birth: inside the window.
    assert lagna_sensitivity(whole_minute - timedelta(minutes=14), FAKE_LAT, FAKE_LON).lagna_changes_within_window
    # Change less than 15 min before birth: inside the window.
    assert lagna_sensitivity(whole_minute + timedelta(minutes=15), FAKE_LAT, FAKE_LON).lagna_changes_within_window
    # Change more than 15 min before birth: outside.
    assert not lagna_sensitivity(whole_minute + timedelta(minutes=16), FAKE_LAT, FAKE_LON).lagna_changes_within_window


@pytest.mark.parametrize(
    ("local", "before", "after"),
    [("00:30", 11, 12), ("02:00", 12, 1), ("03:45", 1, 2), ("10:10", 4, 5), ("16:50", 7, 8), ("22:55", 10, 11)],
)
def test_other_boundaries_on_the_fake_day(local: str, before: int, after: int) -> None:
    result = lagna_sensitivity(_utc(local), FAKE_LAT, FAKE_LON)
    assert result.lagna_changes_within_window
    assert [s.sign_index for s in result.segments] == [before, after]


def test_window_across_midnight() -> None:
    result = lagna_sensitivity(_utc("00:05"), FAKE_LAT, FAKE_LON)
    candidates = result.candidates(IST)
    assert candidates[0]["from_local"] == "23:50:00"
    assert candidates[-1]["to_local"] == "00:20:00"


def test_chart_response_includes_sensitivity_candidates() -> None:
    chart = build_chart_facts(
        ChartRequest(date_of_birth="2010-06-15", time_of_birth="07:50", latitude=FAKE_LAT, longitude=FAKE_LON),
        node=NodeType.MEAN,
    )
    sens = chart.lagna_sensitivity
    assert sens.window_minutes == 15
    assert sens.lagna_changes_within_window is True
    assert [c.value for c in sens.candidates] == ["Gemini", "Cancer"]
    # The given time itself is in the Gemini part of the window.
    assert chart.lagna.sign == "Gemini"
