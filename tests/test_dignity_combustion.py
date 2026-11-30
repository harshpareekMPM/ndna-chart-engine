"""P1-11 dignity (D1 / D9) and P1-12 combustion, table-driven from the approved rules.

Two kinds of tests:
- generated from every row of the rules file (so each row is exercised), and
- hand-written expectations (so a loader that misreads the file cannot pass by agreeing with itself).
"""

from __future__ import annotations

import pytest

from chart_engine.houses import SIGNS
from chart_engine.jyotish import (
    angular_distance,
    compound_relationship,
    dignity,
    dispositor,
    is_combust,
    temporal_score,
)
from chart_engine.rules import load_rules

RULES = load_rules()
GRAHAS = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")


def S(name: str) -> int:
    return SIGNS.index(name) + 1


def _signs(**placed: str) -> dict[str, int]:
    return {g: S(s) for g, s in placed.items()}


# ---------------------------------------------------------------- dignity: per-row (generated)

@pytest.mark.parametrize("graha", GRAHAS)
@pytest.mark.parametrize("degree", [0.0, 15.0, 29.999])
def test_exaltation_rows(graha: str, degree: float) -> None:
    sign = RULES.exaltation[graha]
    assert dignity(graha, sign, degree, {graha: sign}) == "exalted"


@pytest.mark.parametrize("graha", GRAHAS)
def test_debilitation_rows_are_opposite_sign(graha: str) -> None:
    sign = (RULES.exaltation[graha] - 1 + 6) % 12 + 1
    assert RULES.debilitation[graha] == sign
    assert dignity(graha, sign, 10.0, {graha: sign, **{g: sign for g in GRAHAS}}) == "debilitated"


@pytest.mark.parametrize("graha", sorted(RULES.moolatrikona))
def test_moolatrikona_rows_inclusive_exclusive(graha: str) -> None:
    sign, lo, hi = RULES.moolatrikona[graha]
    expected_inside = "exalted" if RULES.exaltation[graha] == sign else "moolatrikona"
    expected_after = "exalted" if RULES.exaltation[graha] == sign else "own"
    signs = {graha: sign}
    assert dignity(graha, sign, float(lo), signs) == expected_inside
    assert dignity(graha, sign, float(hi) - 1e-9, signs) == expected_inside
    if hi < 30:
        assert dignity(graha, sign, float(hi), signs) == expected_after  # to_deg is exclusive


@pytest.mark.parametrize("graha", GRAHAS)
def test_own_sign_rows(graha: str) -> None:
    for sign in RULES.own_signs[graha]:
        signs = {graha: sign}
        mt = RULES.moolatrikona.get(graha)
        for degree in (0.0, 29.5):
            got = dignity(graha, sign, degree, signs)
            if RULES.exaltation[graha] == sign:
                assert got == "exalted"
            elif mt and mt[0] == sign and mt[1] <= degree < mt[2]:
                assert got == "moolatrikona"
            else:
                assert got == "own"


# ---------------------------------------------------------------- dignity: hand-written

@pytest.mark.parametrize(
    "graha, sign, degree, placed, expected",
    [
        # precedence overlaps
        ("Moon", "Taurus", 3.0, {}, "exalted"),  # exalted beats moolatrikona
        ("Moon", "Taurus", 2.0, {}, "exalted"),
        ("Mercury", "Virgo", 15.0, {}, "exalted"),  # exalted beats moolatrikona and own
        ("Mercury", "Virgo", 25.0, {}, "exalted"),
        ("Ketu", "Scorpio", 5.0, {}, "exalted"),  # exalted beats own
        ("Sun", "Leo", 0.0, {}, "moolatrikona"),
        ("Sun", "Leo", 19.999, {}, "moolatrikona"),
        ("Sun", "Leo", 20.0, {}, "own"),  # moolatrikona beats own; to_deg exclusive
        ("Mars", "Aries", 11.9, {}, "moolatrikona"),
        ("Mars", "Aries", 12.0, {}, "own"),
        ("Mars", "Scorpio", 5.0, {}, "own"),
        ("Jupiter", "Sagittarius", 10.0, {}, "own"),
        ("Venus", "Libra", 14.9, {}, "moolatrikona"),
        ("Saturn", "Aquarius", 20.0, {}, "own"),
        ("Rahu", "Aquarius", 1.0, {}, "own"),
        ("Rahu", "Taurus", 1.0, {}, "exalted"),
        ("Rahu", "Scorpio", 1.0, {}, "debilitated"),
        ("Ketu", "Taurus", 1.0, {}, "debilitated"),
        ("Sun", "Libra", 10.0, {}, "debilitated"),
        ("Mars", "Cancer", 28.0, {}, "debilitated"),
        # compound relationship (natural + temporal)
        ("Sun", "Gemini", 5.0, {"Mercury": "Cancer"}, "friend"),  # neutral(0) + 2nd(+1)
        ("Sun", "Gemini", 5.0, {"Mercury": "Gemini"}, "enemy"),  # neutral(0) + 1st(-1)
        ("Sun", "Taurus", 5.0, {"Venus": "Taurus"}, "great_enemy"),  # enemy(-1) + 1st(-1)
        ("Sun", "Taurus", 5.0, {"Venus": "Cancer"}, "neutral"),  # enemy(-1) + 3rd(+1)
        ("Sun", "Sagittarius", 5.0, {"Jupiter": "Aquarius"}, "great_friend"),  # friend + 3rd
        ("Sun", "Sagittarius", 5.0, {"Jupiter": "Aries"}, "neutral"),  # friend + 5th(-1)
        ("Moon", "Aries", 5.0, {"Mars": "Aries"}, "enemy"),  # Moon has no enemies: neutral + 1st
        ("Moon", "Gemini", 5.0, {"Mercury": "Leo"}, "great_friend"),
        ("Rahu", "Leo", 5.0, {"Sun": "Virgo"}, "neutral"),  # enemy + 2nd
        ("Ketu", "Aries", 5.0, {"Mars": "Pisces"}, "great_friend"),  # friend + 12th
        ("Saturn", "Leo", 5.0, {"Sun": "Sagittarius"}, "great_enemy"),  # enemy + 5th
    ],
)
def test_known_dignities(graha: str, sign: str, degree: float, placed: dict, expected: str) -> None:
    signs = {graha: S(sign), **_signs(**placed)}
    assert dignity(graha, S(sign), degree, signs) == expected


@pytest.mark.parametrize("house", range(1, 13))
def test_temporal_houses(house: int) -> None:
    # Dispositor counted from the planet's sign: 2,3,4,10,11,12 -> friend (+1), else enemy (-1).
    planet_sign = S("Gemini")
    other_sign = (planet_sign - 1 + house - 1) % 12 + 1
    assert temporal_score(planet_sign, other_sign) == (1 if house in (2, 3, 4, 10, 11, 12) else -1)


def test_compound_labels_cover_all_scores() -> None:
    # Venus: Mercury friend, Mars neutral, Sun enemy.
    venus = S("Aries")
    assert compound_relationship("Venus", "Mercury", venus, S("Taurus")) == "great_friend"
    assert compound_relationship("Venus", "Mercury", venus, S("Leo")) == "neutral"
    assert compound_relationship("Venus", "Mars", venus, S("Taurus")) == "friend"
    assert compound_relationship("Venus", "Mars", venus, S("Leo")) == "enemy"
    assert compound_relationship("Venus", "Sun", venus, S("Leo")) == "great_enemy"


def test_dispositor_is_sign_lord() -> None:
    assert [dispositor(i) for i in range(1, 13)] == list(RULES.sign_lords)


def test_missing_dispositor_position_is_an_error() -> None:
    with pytest.raises(KeyError):
        dignity("Sun", S("Gemini"), 5.0, {"Sun": S("Gemini")})


# ---------------------------------------------------------------- combustion

@pytest.mark.parametrize("graha", sorted(RULES.combustion_orbs))
@pytest.mark.parametrize("sun", [100.0, 355.0, 3.0])
def test_combustion_orb_rows(graha: str, sun: float) -> None:
    orb = RULES.combustion_orbs[graha]
    for retro in (False, True):
        use = RULES.combustion_orbs_retrograde.get(graha, orb) if retro else orb
        for sgn in (1, -1):
            assert is_combust(graha, (sun + sgn * use) % 360, sun, retro) is True  # exactly at orb
            assert is_combust(graha, (sun + sgn * (use + 1e-6)) % 360, sun, retro) is False


@pytest.mark.parametrize(
    "graha, distance, retro, expected",
    [
        ("Moon", 12.0, False, True),
        ("Moon", 12.01, False, False),
        ("Mars", 17.0, False, True),
        ("Mars", 17.0, True, True),  # no retrograde orb for Mars: same orb
        ("Mercury", 14.0, False, True),
        ("Mercury", 14.0, True, False),  # retrograde orb 12
        ("Mercury", 12.0, True, True),
        ("Venus", 10.0, False, True),
        ("Venus", 9.0, True, False),  # retrograde orb 8
        ("Venus", 8.0, True, True),
        ("Jupiter", 11.0, False, True),
        ("Saturn", 15.0, False, True),
        ("Saturn", 15.5, False, False),
    ],
)
def test_known_combustion(graha: str, distance: float, retro: bool, expected: bool) -> None:
    assert is_combust(graha, 200.0 + distance, 200.0, retro) is expected
    assert is_combust(graha, 200.0 - distance, 200.0, retro) is expected


@pytest.mark.parametrize("graha", ["Sun", "Rahu", "Ketu"])
def test_never_combust(graha: str) -> None:
    assert is_combust(graha, 100.0, 100.0, True) is False
    assert is_combust(graha, 100.0, 100.0, False) is False


def test_combustion_wraps_around_zero() -> None:
    assert angular_distance(354.0, 6.0) == pytest.approx(12.0)
    assert is_combust("Mercury", 6.0, 354.0, True) is True
    assert is_combust("Mercury", 7.0, 354.0, True) is False
    assert is_combust("Mercury", 7.0, 354.0, False) is True
