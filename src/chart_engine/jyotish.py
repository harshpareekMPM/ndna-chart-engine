"""Nakshatra (P1-09), D9 navamsa + vargottama (P1-10), dignity (P1-11) and combustion (P1-12).

Pure functions on sidereal longitudes. Every rule VALUE comes from the approved rules file via
``chart_engine.rules.load_rules()``; this module only implements the textual rules the loader
pins (see ``rules.PINNED_TEXT``).

Boundaries are computed with exact rational arithmetic (``fractions.Fraction`` of the input
double), so a longitude exactly on a nakshatra / pada / navamsa edge always falls into the
later division, and the result never depends on how 13deg20' or 3deg20' round in binary.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Mapping

from chart_engine.rules import GRAHAS, Rules, RulesError, load_rules

_FULL = Fraction(360)
_SIGN = Fraction(30)
_NAVAMSA = Fraction(30, 9)  # "30/9" in the pinned navamsa_d9.rule


def _rules(rules: Rules | None) -> Rules:
    return rules if rules is not None else load_rules()


def _check_graha(graha: str) -> None:
    if graha not in GRAHAS:
        raise ValueError("unknown graha")


def _exact(longitude: float) -> Fraction:
    if not math.isfinite(longitude):
        raise ValueError("longitude must be finite")
    return Fraction(longitude) % _FULL


# ---------------------------------------------------------------- P1-09 nakshatra


@dataclass(frozen=True)
class Nakshatra:
    index: int  # 1..27
    name: str
    name_hi: str
    pada: int  # 1..4
    lord: str


def nakshatra_of(longitude: float, rules: Rules | None = None) -> Nakshatra:
    """Nakshatra, pada and lord (``lord_sequence[index0 mod 9]``) of a sidereal longitude."""
    r = _rules(rules)
    padas = r.nakshatra_count * 4
    q = min(math.floor(_exact(longitude) * padas / _FULL), padas - 1)
    index0, pada0 = divmod(q, 4)
    name, name_hi = r.nakshatra_names[index0]
    return Nakshatra(
        index=index0 + 1,
        name=name,
        name_hi=name_hi,
        pada=pada0 + 1,
        lord=r.nakshatra_lords[index0 % len(r.nakshatra_lords)],
    )


# ---------------------------------------------------------------- P1-10 D9


def _navamsa_parts(longitude: float) -> tuple[int, int, Fraction]:
    """(sign_index0, navamsa part 0..8, degree_in_sign) per the pinned Parashari D9 rule."""
    lon = _exact(longitude)
    sign0 = math.floor(lon / _SIGN)
    degree = lon - sign0 * _SIGN
    part = min(math.floor(degree / _NAVAMSA), 8)
    return sign0, part, degree


def navamsa_sign(longitude: float) -> int:
    """D9 sign index 1..12: ``(sign_index0 * 9 + floor(degree_in_sign / (30/9))) mod 12``."""
    sign0, part, _ = _navamsa_parts(longitude)
    return (sign0 * 9 + part) % 12 + 1


def d9_degree_in_sign(longitude: float) -> float:
    """Degree inside the D9 sign: the position within the navamsa, scaled by 9 to 0..30.

    Used only for the D9 moolatrikona degree range (see README: D9 dignity assumption).
    """
    _, part, degree = _navamsa_parts(longitude)
    value = float((degree - part * _NAVAMSA) * 9)
    return min(value, math.nextafter(30.0, 0.0))


def vargottama(longitude: float) -> bool:
    """True when the D1 sign equals the D9 sign."""
    sign0, _, _ = _navamsa_parts(longitude)
    return navamsa_sign(longitude) == sign0 + 1


# ---------------------------------------------------------------- P1-11 dignity


def dispositor(sign_index: int, rules: Rules | None = None) -> str:
    """Lord of a sign (1..12) from ``sign_lords``."""
    if not 1 <= sign_index <= 12:
        raise ValueError("sign index must be 1..12")
    return _rules(rules).sign_lords[sign_index - 1]


def natural_score(graha: str, other: str, rules: Rules | None = None) -> int:
    r = _rules(rules)
    if other in r.natural_friends[graha]:
        return 1
    if other in r.natural_enemies[graha]:
        return -1
    return 0


def temporal_score(graha_sign: int, other_sign: int, rules: Rules | None = None) -> int:
    """+1 if ``other_sign`` is in a friendly house counted from ``graha_sign``, else -1."""
    house = (other_sign - graha_sign) % 12 + 1
    return 1 if house in _rules(rules).temporal_friend_houses else -1


def compound_relationship(
    graha: str, other: str, graha_sign: int, other_sign: int, rules: Rules | None = None
) -> str:
    """Compound (natural + temporal) relationship label of ``graha`` towards ``other``."""
    r = _rules(rules)
    _check_graha(graha)
    _check_graha(other)
    return r.compound_labels[natural_score(graha, other, r) + temporal_score(graha_sign, other_sign, r)]


def dignity(
    graha: str,
    sign_index: int,
    degree_in_sign: float,
    varga_signs: Mapping[str, int],
    rules: Rules | None = None,
) -> str:
    """Dignity of ``graha`` in ``sign_index`` following ``dignity_precedence`` in file order.

    ``varga_signs`` maps grahas to their sign in the SAME varga (D1 signs for D1 dignity, D9 signs
    for D9 dignity); it must contain the dispositor if the compound step is reached.
    """
    r = _rules(rules)
    _check_graha(graha)
    if not 1 <= sign_index <= 12:
        raise ValueError("sign index must be 1..12")
    for step in r.dignity_precedence:
        if step == "exalted" and r.exaltation[graha] == sign_index:
            return step
        if step == "debilitated" and r.debilitation[graha] == sign_index:
            return step
        if step == "moolatrikona":
            mt = r.moolatrikona.get(graha)
            if mt is not None and mt[0] == sign_index and mt[1] <= degree_in_sign < mt[2]:
                return step
        if step == "own" and sign_index in r.own_signs[graha]:
            return step
        if step == "compound_relationship":
            lord = dispositor(sign_index, r)
            if lord == graha:  # cannot happen: own_signs are validated against sign_lords
                raise RulesError("planet is its own dispositor but not in its own sign")
            return compound_relationship(graha, lord, sign_index, varga_signs[lord], r)
    raise RulesError("dignity_precedence ended without a result")  # unreachable after validation


# ---------------------------------------------------------------- P1-12 combustion


def angular_distance(a: float, b: float) -> float:
    """Shortest angular distance between two longitudes, 0..180 degrees."""
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def is_combust(
    graha: str, longitude: float, sun_longitude: float, retrograde: bool, rules: Rules | None = None
) -> bool:
    """Combust if the angular distance to the Sun is <= the orb (retrograde orb when given)."""
    r = _rules(rules)
    _check_graha(graha)
    if graha in r.never_combust:
        return False
    orb = r.combustion_orbs[graha]
    if retrograde and graha in r.combustion_orbs_retrograde:
        orb = r.combustion_orbs_retrograde[graha]
    return angular_distance(longitude, sun_longitude) <= orb
