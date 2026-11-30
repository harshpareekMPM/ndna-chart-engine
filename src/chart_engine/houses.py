"""Signs and whole-sign houses (house 1 = the Lagna's sign, DESIGN.md 9.6).

Pure arithmetic on sidereal longitudes; no astrology tables.
"""

from __future__ import annotations

SIGNS: tuple[str, ...] = (
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
)


def sign_index(longitude: float) -> int:
    """1 = Aries ... 12 = Pisces, for a longitude in degrees."""
    return int((longitude % 360.0) // 30.0) % 12 + 1


def sign_name(index: int) -> str:
    return SIGNS[index - 1]


def degree_in_sign(longitude: float) -> float:
    value = (longitude % 360.0) % 30.0
    return 0.0 if value >= 30.0 else value


def whole_sign_houses(lagna_sign: int) -> list[tuple[int, int]]:
    """``[(house, sign_index), ...]`` for houses 1..12."""
    if not 1 <= lagna_sign <= 12:
        raise ValueError("lagna_sign must be 1..12")
    return [(house, (lagna_sign - 1 + house - 1) % 12 + 1) for house in range(1, 13)]


def house_of(planet_sign: int, lagna_sign: int) -> int:
    """Whole-sign house (1..12) of a planet in ``planet_sign`` for a Lagna in ``lagna_sign``."""
    if not (1 <= planet_sign <= 12 and 1 <= lagna_sign <= 12):
        raise ValueError("sign indices must be 1..12")
    return (planet_sign - lagna_sign) % 12 + 1
