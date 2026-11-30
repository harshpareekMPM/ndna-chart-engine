"""P1-06: Swiss Ephemeris wrapper (Moshier / .se1, Lahiri, 9 grahas, node type, range).

Sanity values are independent public astronomy, not copied from any astrology software:
- Lahiri ayanamsa definition: 23 deg 15 min 00.658 sec on 1956-03-21 (Indian Calendar Reform Committee).
- Sun: Meeus, Astronomical Algorithms ch. 25 low-precision apparent longitude (~0.01 deg).
- Mean lunar node: Meeus ch. 47 (eq. 47.7) polynomial.
"""

from __future__ import annotations

import math
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import swisseph as swe

from chart_engine.config import ConfigError, EphemerisSettings, NodeType, node_type
from chart_engine.ephemeris import (
    GRAHAS,
    DateOutOfRangeError,
    EphemerisError,
    graha_positions,
    julian_day_ut,
)

MOSHIER = EphemerisSettings(mode="moshier", ephe_path=None)
UTC = timezone.utc
J2000_UT = datetime(2000, 1, 1, 12, 0, tzinfo=UTC)


def _angle_diff(a: float, b: float) -> float:
    return (a - b + 180.0) % 360.0 - 180.0


def _mean_ayanamsa(jd: float) -> float:
    swe.set_sid_mode(swe.SIDM_LAHIRI, 0, 0)
    return swe.get_ayanamsa_ex_ut(jd, swe.FLG_MOSEPH | swe.FLG_NONUT)[1]


# --- configuration -----------------------------------------------------------------------

def test_node_type_missing_is_a_clear_error() -> None:
    with pytest.raises(ConfigError, match="NODE_TYPE"):
        node_type()
    with pytest.raises(ConfigError, match="NODE_TYPE"):
        graha_positions(J2000_UT, settings=MOSHIER)


@pytest.mark.parametrize("raw", ["", "  ", "mean_node", "osculating", "1"])
def test_node_type_invalid(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("NODE_TYPE", raw)
    with pytest.raises(ConfigError):
        node_type()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("MEAN", NodeType.MEAN), ("TRUE", NodeType.TRUE), ("mean", NodeType.MEAN), (" True ", NodeType.TRUE)],
)
def test_node_type_from_env(monkeypatch: pytest.MonkeyPatch, raw: str, expected: NodeType) -> None:
    monkeypatch.setenv("NODE_TYPE", raw)
    assert node_type() is expected
    assert graha_positions(J2000_UT, settings=MOSHIER).node_type is expected


# --- positions -----------------------------------------------------------------------------

@pytest.mark.parametrize("node", [NodeType.MEAN, NodeType.TRUE])
def test_nine_grahas_in_order_with_ketu_opposite_rahu(node: NodeType) -> None:
    result = graha_positions(datetime(2010, 6, 15, 3, 33, tzinfo=UTC), node=node, settings=MOSHIER)
    assert tuple(p.graha for p in result.grahas) == GRAHAS
    assert result.mode == "moshier"
    for p in result.grahas:
        assert 0.0 <= p.longitude < 360.0
        assert p.retrograde == (p.speed < 0)
    rahu, ketu = result.by_name("Rahu"), result.by_name("Ketu")
    assert abs(_angle_diff(ketu.longitude, rahu.longitude + 180.0)) < 1e-9
    assert ketu.speed == rahu.speed and ketu.retrograde == rahu.retrograde


def test_mean_and_true_node_differ_but_stay_close() -> None:
    t = datetime(2010, 6, 15, 3, 33, tzinfo=UTC)
    mean_run = graha_positions(t, node=NodeType.MEAN, settings=MOSHIER)
    true_run = graha_positions(t, node=NodeType.TRUE, settings=MOSHIER)
    mean, true = mean_run.by_name("Rahu"), true_run.by_name("Rahu")
    assert mean.longitude != true.longitude
    assert abs(_angle_diff(mean.longitude, true.longitude)) < 2.0  # true node oscillates ~1.5 deg
    assert mean_run.grahas[:7] == true_run.grahas[:7]  # planets do not depend on the node setting


def test_mean_node_always_retrograde_sun_moon_never() -> None:
    t = datetime(1950, 1, 1, tzinfo=UTC)
    for _ in range(40):
        r = graha_positions(t, node=NodeType.MEAN, settings=MOSHIER)
        assert r.by_name("Rahu").retrograde and r.by_name("Ketu").retrograde
        assert not r.by_name("Sun").retrograde and not r.by_name("Moon").retrograde
        t += timedelta(days=97)


def test_mars_retrograde_at_2003_opposition() -> None:
    # Public fact: Mars was at opposition (closest approach) on 2003-08-28, i.e. retrograde.
    r = graha_positions(datetime(2003, 8, 28, 12, tzinfo=UTC), node=NodeType.MEAN, settings=MOSHIER)
    assert r.by_name("Mars").retrograde
    r = graha_positions(datetime(2003, 3, 1, 12, tzinfo=UTC), node=NodeType.MEAN, settings=MOSHIER)
    assert not r.by_name("Mars").retrograde


def test_mercury_has_three_or_four_retrograde_periods_a_year() -> None:
    t = datetime(2010, 1, 1, tzinfo=UTC)
    flags = []
    for _ in range(366):
        flags.append(graha_positions(t, node=NodeType.MEAN, settings=MOSHIER).by_name("Mercury").retrograde)
        t += timedelta(days=1)
    starts = sum(1 for a, b in zip(flags, flags[1:]) if b and not a) + (1 if flags[0] else 0)
    assert 3 <= starts <= 4
    assert 0.12 < sum(flags) / len(flags) < 0.30


def test_deterministic() -> None:
    t = datetime(1985, 11, 20, 18, 5, tzinfo=UTC)
    a = graha_positions(t, node=NodeType.TRUE, settings=MOSHIER)
    b = graha_positions(t, node=NodeType.TRUE, settings=MOSHIER)
    assert a == b


# --- independent sanity values ------------------------------------------------------------

def test_lahiri_ayanamsa_definition_1956() -> None:
    # Lahiri: 23 deg 15 min 00.658 sec on 1956-03-21 (0h). Swiss Ephemeris positions use this
    # nutation-inclusive ayanamsa; allow 1 arcsecond.
    r = graha_positions(datetime(1956, 3, 21, tzinfo=UTC), node=NodeType.MEAN, settings=MOSHIER)
    expected = 23 + 15 / 60 + 0.658 / 3600
    assert abs(r.ayanamsa - expected) * 3600 < 1.0


def test_lahiri_ayanamsa_at_j2000_about_23d51m() -> None:
    r = graha_positions(J2000_UT, node=NodeType.MEAN, settings=MOSHIER)
    degrees, minutes = int(r.ayanamsa), int((r.ayanamsa % 1) * 60)
    assert (degrees, minutes) == (23, 51)


def _meeus_sun_apparent(jd: float) -> float:
    t = (jd - 2451545.0) / 36525.0
    l0 = 280.46646 + 36000.76983 * t + 0.0003032 * t * t
    m = math.radians(357.52911 + 35999.05029 * t - 0.0001537 * t * t)
    c = (
        (1.914602 - 0.004817 * t - 0.000014 * t * t) * math.sin(m)
        + (0.019993 - 0.000101 * t) * math.sin(2 * m)
        + 0.000289 * math.sin(3 * m)
    )
    omega = math.radians(125.04 - 1934.136 * t)
    return (l0 + c - 0.00569 - 0.00478 * math.sin(omega)) % 360.0


@pytest.mark.parametrize("when", [J2000_UT, datetime(1950, 3, 21, tzinfo=UTC), datetime(2025, 9, 1, 6, tzinfo=UTC)])
def test_sun_matches_meeus_low_precision(when: datetime) -> None:
    r = graha_positions(when, node=NodeType.MEAN, settings=MOSHIER)
    tropical = r.by_name("Sun").longitude + r.ayanamsa
    assert abs(_angle_diff(tropical, _meeus_sun_apparent(r.jd_ut))) < 0.01


@pytest.mark.parametrize("when", [J2000_UT, datetime(1900, 1, 1, tzinfo=UTC), datetime(2050, 6, 1, tzinfo=UTC)])
def test_mean_node_matches_meeus(when: datetime) -> None:
    r = graha_positions(when, node=NodeType.MEAN, settings=MOSHIER)
    t = (r.jd_ut - 2451545.0) / 36525.0
    omega = 125.0445479 - 1934.1362891 * t + 0.0020754 * t**2 + t**3 / 467441 - t**4 / 60616000
    # Sidereal apparent node + mean ayanamsa = mean node w.r.t. the mean equinox of date.
    tropical_mean = r.by_name("Rahu").longitude + _mean_ayanamsa(r.jd_ut)
    assert abs(_angle_diff(tropical_mean, omega)) < 0.002


# --- date range ---------------------------------------------------------------------------

@pytest.mark.parametrize("when", [datetime(1800, 1, 1, tzinfo=UTC), datetime(2399, 12, 31, 23, 59, tzinfo=UTC)])
def test_supported_range_edges_accepted(when: datetime) -> None:
    assert len(graha_positions(when, node=NodeType.MEAN, settings=MOSHIER).grahas) == 9


@pytest.mark.parametrize(
    "when",
    [datetime(1799, 12, 31, 23, 59, tzinfo=UTC), datetime(2400, 1, 1, tzinfo=UTC), datetime(1, 1, 1, tzinfo=UTC)],
)
def test_out_of_range_rejected(when: datetime) -> None:
    with pytest.raises(DateOutOfRangeError, match="supported range"):
        graha_positions(when, node=NodeType.MEAN, settings=MOSHIER)


def test_naive_datetime_rejected() -> None:
    with pytest.raises(ValueError):
        julian_day_ut(datetime(2000, 1, 1))


def test_julian_day_j2000() -> None:
    assert julian_day_ut(J2000_UT) == 2451545.0


# --- ephemeris modes ----------------------------------------------------------------------

def test_moshier_is_used_by_default() -> None:
    assert graha_positions(J2000_UT, node=NodeType.MEAN).mode == "moshier"


def test_swiss_files_mode_without_files_fails_loudly(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("SE_EPHE_PATH", str(tmp_path))  # exists but holds no .se1 files
    with pytest.raises(EphemerisError, match="se1"):
        graha_positions(J2000_UT, node=NodeType.MEAN)


def _real_ephe_dir() -> str | None:
    path = os.environ.get("TEST_SE_EPHE_PATH", "")
    return path if path and list(Path(path).glob("*.se1")) else None


@pytest.mark.skipif(_real_ephe_dir() is None, reason="set TEST_SE_EPHE_PATH to a directory with .se1 files")
@pytest.mark.parametrize("node", [NodeType.MEAN, NodeType.TRUE])
def test_swiss_files_mode_agrees_with_moshier_within_1_arcmin(node: NodeType) -> None:
    files = EphemerisSettings(mode="swiss_files", ephe_path=_real_ephe_dir())
    for when in (datetime(1947, 8, 15, tzinfo=UTC), J2000_UT, datetime(2030, 1, 1, tzinfo=UTC)):
        a = graha_positions(when, node=node, settings=files)
        b = graha_positions(when, node=node, settings=MOSHIER)
        assert a.mode == "swiss_files"
        for pa, pb in zip(a.grahas, b.grahas):
            assert abs(_angle_diff(pa.longitude, pb.longitude)) * 60 < 1.0, pa.graha
