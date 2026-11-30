"""P1-09 nakshatra / pada / lord and P1-10 D9 navamsa + vargottama, incl. exact boundaries."""

from __future__ import annotations

import math
from fractions import Fraction

import pytest

from chart_engine.houses import SIGNS, sign_index
from chart_engine.jyotish import d9_degree_in_sign, nakshatra_of, navamsa_sign, vargottama
from chart_engine.rules import load_rules

RULES = load_rules()
NAK_SPAN = Fraction(360, 27)
PADA_SPAN = Fraction(360, 108)


def _exact_pada_index0(lon: float) -> int:
    """0..107: global pada (= navamsa) index computed with exact rational arithmetic."""
    return math.floor(Fraction(lon) / PADA_SPAN)


# ---------------------------------------------------------------- nakshatra / pada / lord

@pytest.mark.parametrize(
    "lon, index, name, pada, lord",
    [
        (0.0, 1, "Ashwini", 1, "Ketu"),
        (3.0, 1, "Ashwini", 1, "Ketu"),
        (3 + 20 / 60, 1, "Ashwini", 2, "Ketu"),
        (13 + 20 / 60, 2, "Bharani", 1, "Venus"),
        (40 + 0.5, 4, "Rohini", 1, "Moon"),
        (120.0, 10, "Magha", 1, "Ketu"),
        (119.999999, 9, "Ashlesha", 4, "Mercury"),
        (200.0, 16, "Vishakha", 1, "Jupiter"),  # 200 = 15 * 13deg20' exactly
        (346 + 40 / 60, 27, "Revati", 1, "Mercury"),
        (359.999999, 27, "Revati", 4, "Mercury"),
        (math.nextafter(360.0, 0.0), 27, "Revati", 4, "Mercury"),
    ],
)
def test_known_nakshatras(lon: float, index: int, name: str, pada: int, lord: str) -> None:
    n = nakshatra_of(lon)
    assert (n.index, n.name, n.pada, n.lord) == (index, name, pada, lord)


def test_360_wraps_to_ashwini() -> None:
    n = nakshatra_of(360.0)
    assert (n.index, n.pada) == (1, 1)


def test_hindi_name_carried() -> None:
    assert nakshatra_of(0.0).name_hi == "अश्विनी"


@pytest.mark.parametrize("k", range(0, 108))
def test_every_pada_boundary_exact(k: int) -> None:
    edge = float(k * PADA_SPAN)  # nearest double to the true edge (may fall either side)
    for lon in (math.nextafter(edge, -1.0), edge, math.nextafter(edge, 361.0)):
        if not 0.0 <= lon < 360.0:
            continue
        q = _exact_pada_index0(lon)
        n = nakshatra_of(lon)
        assert (n.index, n.pada) == (q // 4 + 1, q % 4 + 1), (k, lon)
        assert n.lord == RULES.nakshatra_lords[(n.index - 1) % 9]
        assert n.name == RULES.nakshatra_names[n.index - 1][0]


def test_lords_follow_sequence_for_all_27() -> None:
    lords = [nakshatra_of(float((i + Fraction(1, 2)) * NAK_SPAN)).lord for i in range(27)]
    seq = list(RULES.nakshatra_lords)
    assert lords == seq * 3
    # Spot checks independent of the loader (classical Vimshottari order).
    assert lords[3] == "Moon" and lords[5] == "Rahu" and lords[26] == "Mercury"


# ---------------------------------------------------------------- D9

@pytest.mark.parametrize(
    "lon, d9",
    [
        (0.0, "Aries"),  # movable sign starts from itself
        (29.99, "Sagittarius"),
        (30.0, "Capricorn"),  # fixed sign starts from the 9th
        (60.0, "Libra"),  # dual sign starts from the 5th
        (90.0, "Cancer"),
        (3 + 20 / 60, "Taurus"),
        (3.3, "Aries"),
        (359.999, "Pisces"),
        (math.nextafter(360.0, 0.0), "Pisces"),
        (45.0, "Taurus"),  # Taurus 15deg: 5th navamsa of Taurus (Capricorn..Taurus)
    ],
)
def test_known_d9(lon: float, d9: str) -> None:
    assert SIGNS[navamsa_sign(lon) - 1] == d9


@pytest.mark.parametrize("k", range(0, 108))
def test_every_navamsa_boundary_exact(k: int) -> None:
    edge = float(k * PADA_SPAN)
    for lon in (math.nextafter(edge, -1.0), edge, math.nextafter(edge, 361.0)):
        if not 0.0 <= lon < 360.0:
            continue
        # Parashari rule: d9_index0 = (sign_index0 * 9 + floor(deg / (30/9))) mod 12, which equals
        # the global navamsa index mod 12.
        assert navamsa_sign(lon) == _exact_pada_index0(lon) % 12 + 1, (k, lon)


def test_d9_matches_rule_formula_on_a_grid() -> None:
    for i in range(0, 36000):
        lon = i / 100
        s0 = int(Fraction(lon) // 30)
        deg = Fraction(lon) - 30 * s0
        expected = (s0 * 9 + math.floor(deg / Fraction(30, 9))) % 12 + 1
        assert navamsa_sign(lon) == expected, lon


@pytest.mark.parametrize(
    "lon, expected",
    [
        (0.0, 0.0),
        (1.0, 9.0),
        (3 + 20 / 60 - 1e-9, 30.0 - 9e-9),
        (45.0, 15.0),
    ],
)
def test_d9_degree_in_sign(lon: float, expected: float) -> None:
    assert d9_degree_in_sign(lon) == pytest.approx(expected, abs=1e-6)
    assert 0.0 <= d9_degree_in_sign(lon) < 30.0


@pytest.mark.parametrize(
    "lon, expected",
    [
        (0.0, True),  # Aries 0 -> D9 Aries
        (3.2, True),
        (3 + 20 / 60, False),
        (30 + 13 + 20 / 60, True),  # Taurus 13deg20' -> D9 Taurus
        (30 + 13.3, False),
        (60 + 26 + 40 / 60, True),  # Gemini last navamsa -> Gemini
        (359.0, True),  # Pisces last navamsa -> Pisces
        (100.0, False),
    ],
)
def test_vargottama(lon: float, expected: bool) -> None:
    assert vargottama(lon) is expected
    assert vargottama(lon) == (sign_index(lon) == navamsa_sign(lon))
