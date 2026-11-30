"""Thin wrapper around the Swiss Ephemeris (pyswisseph), used under AGPL-3.0.

- Ephemeris: Moshier (built in) by default, or ``.se1`` files from ``SE_EPHE_PATH``
  (see ``config.ephemeris_settings``). In file mode a silent fallback to Moshier is an error.
- Zodiac: sidereal, Lahiri (``swe.SIDM_LAHIRI``), apparent positions as returned by
  ``swe.calc_ut`` with ``FLG_SIDEREAL``.
- Nodes: Rahu = ``swe.MEAN_NODE`` or ``swe.TRUE_NODE`` from the required ``NODE_TYPE`` config;
  Ketu = Rahu + 180 degrees (ADR 0003).
- Lagna: sidereal ascendant from ``swe.houses_ex`` (the ascendant does not depend on the house
  system; we ask for whole-sign ``W``).

Swiss Ephemeris keeps global state (sidereal mode, ephemeris path), so every call that touches
it holds ``_SWE_LOCK``.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime, timezone

import swisseph as swe

from chart_engine.config import EphemerisSettings, NodeType, ephemeris_settings, node_type as configured_node_type

GRAHAS: tuple[str, ...] = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")

_BODIES = {
    "Sun": swe.SUN,
    "Moon": swe.MOON,
    "Mars": swe.MARS,
    "Mercury": swe.MERCURY,
    "Jupiter": swe.JUPITER,
    "Venus": swe.VENUS,
    "Saturn": swe.SATURN,
}
_NODE_BODY = {NodeType.MEAN: swe.MEAN_NODE, NodeType.TRUE: swe.TRUE_NODE}

# Supported instants (UTC): [SUPPORTED_START, SUPPORTED_END). Chosen so that both modes behave
# the same: the standard Swiss Ephemeris files (sepl_18 / semo_18) cover 1800-2400, and
# Moshier covers a much wider range. Births outside this range are rejected.
SUPPORTED_START = datetime(1800, 1, 1, tzinfo=timezone.utc)
SUPPORTED_END = datetime(2400, 1, 1, tzinfo=timezone.utc)

_SWE_LOCK = threading.RLock()
_current_path: list[str | None] = [None]


class EphemerisError(RuntimeError):
    """The ephemeris could not deliver a position as configured."""


class DateOutOfRangeError(EphemerisError, ValueError):
    """The instant is outside the supported date range."""


@dataclass(frozen=True)
class GrahaPosition:
    graha: str
    longitude: float  # sidereal (Lahiri), degrees in [0, 360)
    speed: float  # degrees per day (sidereal longitude)
    retrograde: bool  # speed < 0


@dataclass(frozen=True)
class GrahaPositions:
    jd_ut: float
    ayanamsa: float  # Lahiri ayanamsa in degrees, consistent with the positions
    node_type: NodeType
    mode: str  # "moshier" or "swiss_files"
    grahas: tuple[GrahaPosition, ...]  # in GRAHAS order

    def by_name(self, graha: str) -> GrahaPosition:
        return self.grahas[GRAHAS.index(graha)]


def check_supported(utc: datetime) -> None:
    if utc.tzinfo is None:
        raise ValueError("a timezone-aware UTC datetime is required")
    if not (SUPPORTED_START <= utc < SUPPORTED_END):
        raise DateOutOfRangeError(
            f"date outside the supported range {SUPPORTED_START.year}-01-01 .. {SUPPORTED_END.year - 1}-12-31 (UTC)"
        )


def julian_day_ut(utc: datetime) -> float:
    """Julian day (UT) of an aware datetime. Range-checked."""
    check_supported(utc)
    u = utc.astimezone(timezone.utc)
    hours = u.hour + u.minute / 60 + (u.second + u.microsecond / 1e6) / 3600
    return swe.julday(u.year, u.month, u.day, hours, swe.GREG_CAL)


def _normalize(longitude: float) -> float:
    value = longitude % 360.0
    return 0.0 if value >= 360.0 else value


def _prepare(settings: EphemerisSettings) -> int:
    """Set Swiss Ephemeris global state; return the ephemeris flag. Caller holds the lock."""
    swe.set_sid_mode(swe.SIDM_LAHIRI, 0, 0)
    if settings.mode == "swiss_files":
        if _current_path[0] != settings.ephe_path:
            swe.set_ephe_path(settings.ephe_path)
            _current_path[0] = settings.ephe_path
        return swe.FLG_SWIEPH
    return swe.FLG_MOSEPH


def _calc(jd_ut: float, body: int, flags: int, settings: EphemerisSettings) -> tuple[float, float]:
    try:
        values, retflag = swe.calc_ut(jd_ut, body, flags)
    except swe.Error as exc:
        raise EphemerisError(str(exc)) from None
    if settings.mode == "swiss_files" and not (retflag & swe.FLG_SWIEPH):
        raise EphemerisError(
            "Swiss Ephemeris .se1 files for this date were not found in SE_EPHE_PATH "
            "(refusing to fall back to Moshier silently)"
        )
    return values[0], values[3]


def graha_positions(
    utc: datetime,
    *,
    node: NodeType | None = None,
    settings: EphemerisSettings | None = None,
) -> GrahaPositions:
    """Sidereal (Lahiri) longitude, speed and retrograde flag for all 9 grahas.

    ``node`` and ``settings`` default to the environment configuration; ``NODE_TYPE`` is
    required (``ConfigError`` if missing).
    """
    node = node if node is not None else configured_node_type()
    settings = settings if settings is not None else ephemeris_settings()
    jd = julian_day_ut(utc)
    with _SWE_LOCK:
        ephe_flag = _prepare(settings)
        flags = ephe_flag | swe.FLG_SIDEREAL | swe.FLG_SPEED
        positions: list[GrahaPosition] = []
        for name, body in _BODIES.items():
            lon, speed = _calc(jd, body, flags, settings)
            positions.append(GrahaPosition(name, _normalize(lon), speed, speed < 0))
        rahu_lon, rahu_speed = _calc(jd, _NODE_BODY[node], flags, settings)
        try:
            _, ayanamsa = swe.get_ayanamsa_ex_ut(jd, ephe_flag)
        except swe.Error as exc:
            raise EphemerisError(str(exc)) from None
    rahu_lon = _normalize(rahu_lon)
    positions.append(GrahaPosition("Rahu", rahu_lon, rahu_speed, rahu_speed < 0))
    positions.append(GrahaPosition("Ketu", _normalize(rahu_lon + 180.0), rahu_speed, rahu_speed < 0))
    return GrahaPositions(jd_ut=jd, ayanamsa=ayanamsa, node_type=node, mode=settings.mode, grahas=tuple(positions))


def sidereal_ascendant(utc: datetime, latitude: float, longitude: float) -> float:
    """Sidereal (Lahiri) ascendant longitude in degrees [0, 360)."""
    if not (-90.0 <= latitude <= 90.0) or not (-180.0 <= longitude <= 180.0):
        raise ValueError("latitude/longitude out of range")
    jd = julian_day_ut(utc)
    with _SWE_LOCK:
        swe.set_sid_mode(swe.SIDM_LAHIRI, 0, 0)
        try:
            _cusps, ascmc = swe.houses_ex(jd, latitude, longitude, b"W", swe.FLG_SIDEREAL)
        except swe.Error as exc:
            raise EphemerisError(str(exc)) from None
    return _normalize(ascmc[0])
