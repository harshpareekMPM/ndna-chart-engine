"""P1-07: sidereal Lagna, whole-sign houses, planet -> house.

The Lagna is cross-checked against an independent textbook ascendant formula
(Meeus, Astronomical Algorithms: mean sidereal time eq. 12.4, mean obliquity eq. 22.2,
ascendant from RAMC/obliquity/latitude), minus the mean Lahiri ayanamsa.
All birth data are FAKE.
"""

from __future__ import annotations

import math
from datetime import date, datetime, time, timezone

import pytest
import swisseph as swe

from chart_engine.chart import build_chart_facts
from chart_engine.config import NodeType
from chart_engine.ephemeris import julian_day_ut, sidereal_ascendant
from chart_engine.houses import SIGNS, degree_in_sign, house_of, sign_index, sign_name, whole_sign_houses
from chart_engine.models import ChartRequest
from chart_engine.timezones import resolve_local_time

from conftest import FAKE_LAT, FAKE_LON

UTC = timezone.utc


def _angle_diff(a: float, b: float) -> float:
    return (a - b + 180.0) % 360.0 - 180.0


def independent_sidereal_ascendant(utc: datetime, lat: float, lon: float) -> float:
    jd = julian_day_ut(utc)
    t = (jd - 2451545.0) / 36525.0
    gmst = 280.46061837 + 360.98564736629 * (jd - 2451545.0) + 0.000387933 * t * t - t**3 / 38710000.0
    ramc = math.radians((gmst + lon) % 360.0)
    eps = math.radians(23.0 + 26.0 / 60 + 21.448 / 3600 - (46.8150 * t + 0.00059 * t * t - 0.001813 * t**3) / 3600)
    phi = math.radians(lat)
    tropical = math.degrees(math.atan2(math.cos(ramc), -(math.sin(ramc) * math.cos(eps) + math.tan(phi) * math.sin(eps))))
    swe.set_sid_mode(swe.SIDM_LAHIRI, 0, 0)
    mean_ayanamsa = swe.get_ayanamsa_ex_ut(jd, swe.FLG_MOSEPH | swe.FLG_NONUT)[1]
    return (tropical - mean_ayanamsa) % 360.0


# Fake date 2010-06-15 at 23.0 N, 77.0 E (Asia/Kolkata): one local time per Lagna sign,
# each about mid-sign (~15 deg), so the expected sign is far from any boundary.
TWELVE_LAGNAS = [
    ("02:51", "Aries"),
    ("04:40", "Taurus"),
    ("06:47", "Gemini"),
    ("09:03", "Cancer"),
    ("11:17", "Leo"),
    ("13:27", "Virgo"),
    ("15:39", "Libra"),
    ("17:56", "Scorpio"),
    ("20:08", "Sagittarius"),
    ("22:04", "Capricorn"),
    ("23:43", "Aquarius"),
    ("01:17", "Pisces"),
]


def test_table_covers_all_twelve_signs() -> None:
    assert sorted(sign for _, sign in TWELVE_LAGNAS) == sorted(SIGNS)


@pytest.mark.parametrize(("local", "expected"), TWELVE_LAGNAS)
def test_lagna_for_each_of_the_twelve_signs(local: str, expected: str) -> None:
    hh, mm = (int(x) for x in local.split(":"))
    utc = resolve_local_time(date(2010, 6, 15), time(hh, mm)).utc
    asc = sidereal_ascendant(utc, FAKE_LAT, FAKE_LON)
    assert sign_name(sign_index(asc)) == expected
    assert 10.0 < degree_in_sign(asc) < 20.0
    assert abs(_angle_diff(asc, independent_sidereal_ascendant(utc, FAKE_LAT, FAKE_LON))) < 0.01


@pytest.mark.parametrize(
    ("utc", "lat", "lon"),
    [
        (datetime(1975, 2, 3, 4, 5, tzinfo=UTC), -33.9, 18.4),  # southern hemisphere
        (datetime(1999, 12, 31, 23, 0, tzinfo=UTC), 40.7, -74.0),  # western longitude
        (datetime(1943, 6, 1, 6, 0, tzinfo=UTC), 8.5, 76.9),  # near the equator, war-time era
        (datetime(2030, 9, 9, 15, 30, tzinfo=UTC), 34.1, 74.8),  # northern India
        (datetime(1850, 1, 1, 0, 0, tzinfo=UTC), 0.0, 0.0),
    ],
)
def test_lagna_matches_independent_formula(utc: datetime, lat: float, lon: float) -> None:
    assert abs(_angle_diff(sidereal_ascendant(utc, lat, lon), independent_sidereal_ascendant(utc, lat, lon))) < 0.01


def test_lagna_rejects_bad_coordinates() -> None:
    with pytest.raises(ValueError):
        sidereal_ascendant(datetime(2000, 1, 1, tzinfo=UTC), 91.0, 0.0)
    with pytest.raises(ValueError):
        sidereal_ascendant(datetime(2000, 1, 1, tzinfo=UTC), 0.0, 181.0)


# --- signs and whole-sign houses ----------------------------------------------------------

@pytest.mark.parametrize(
    ("longitude", "index", "deg"),
    [(0.0, 1, 0.0), (29.999, 1, 29.999), (30.0, 2, 0.0), (359.999, 12, 29.999), (360.0, 1, 0.0), (-0.5, 12, 29.5), (195.25, 7, 15.25)],
)
def test_sign_index_and_degree(longitude: float, index: int, deg: float) -> None:
    assert sign_index(longitude) == index
    assert degree_in_sign(longitude) == pytest.approx(deg)


def test_whole_sign_houses_start_at_lagna_sign() -> None:
    assert whole_sign_houses(1) == [(h, h) for h in range(1, 13)]
    assert whole_sign_houses(4)[:3] == [(1, 4), (2, 5), (3, 6)]
    assert whole_sign_houses(4)[-1] == (12, 3)
    assert whole_sign_houses(12)[1] == (2, 1)


@pytest.mark.parametrize(("planet_sign", "lagna_sign", "house"), [(1, 1, 1), (4, 1, 4), (1, 4, 10), (12, 1, 12), (1, 12, 2), (7, 7, 1), (6, 7, 12)])
def test_house_of_examples(planet_sign: int, lagna_sign: int, house: int) -> None:
    assert house_of(planet_sign, lagna_sign) == house


def test_house_of_is_consistent_with_house_list_for_every_combination() -> None:
    for lagna in range(1, 13):
        for house, sign in whole_sign_houses(lagna):
            assert house_of(sign, lagna) == house


@pytest.mark.parametrize("bad", [(0, 1), (13, 1), (1, 0)])
def test_house_of_rejects_bad_signs(bad: tuple[int, int]) -> None:
    with pytest.raises(ValueError):
        house_of(*bad)


@pytest.mark.parametrize(("local", "expected"), TWELVE_LAGNAS[:4])
def test_chart_planet_houses_follow_whole_sign_rule(local: str, expected: str) -> None:
    req = ChartRequest(date_of_birth="2010-06-15", time_of_birth=local, latitude=FAKE_LAT, longitude=FAKE_LON)
    chart = build_chart_facts(req, node=NodeType.MEAN)
    assert chart.lagna.sign == expected
    assert chart.houses[0].sign == expected
    sign_to_house = {h.sign_index: h.house for h in chart.houses}
    for planet in chart.planets:
        assert planet.house == sign_to_house[planet.sign_index]
        assert planet.house == (planet.sign_index - chart.lagna.sign_index) % 12 + 1
