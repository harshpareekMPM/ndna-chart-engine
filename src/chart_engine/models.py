"""Pydantic models for the chart contract.

They mirror ``schemas/chart.schema.json`` (an identical copy of NDNA
``packages/shared/schemas/chart.schema.json``); tests validate model output against that
schema. Keep the two in step and bump ``SCHEMA_VERSION`` with any change.
"""

from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCHEMA_VERSION = "0.2.0"

Graha = Literal["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
Sign = Literal[
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]
# Dignity labels: the four dignity steps plus the compound-relationship labels from the rules file.
Dignity = Literal[
    "exalted", "moolatrikona", "own",
    "great_friend", "friend", "neutral", "enemy", "great_enemy",
    "debilitated",
]
# Features not built yet. The verified pre-1955 time-zone override table (P1-04/P1-05) is the
# only one left: until it exists, offsets always come from IANA.
NotYetProvided = Literal["pre_1955_tz_override"]

_LOCAL_TIME = r"^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ChartRequest(_Strict):
    date_of_birth: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    time_of_birth: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")  # required, not nullable
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    tz: str = Field(default="Asia/Kolkata", min_length=1)

    @field_validator("date_of_birth")
    @classmethod
    def _real_date(cls, value: str) -> str:
        date.fromisoformat(value)  # raises ValueError for e.g. 2001-02-30
        return value


class NakshatraPosition(_Strict):
    index: int = Field(ge=1, le=27)
    name: str  # English transliteration, DESIGN.md section 2
    name_hi: str
    pada: int = Field(ge=1, le=4)


class Planet(_Strict):
    graha: Graha
    longitude: float = Field(ge=0, lt=360)
    sign_index: int = Field(ge=1, le=12)
    sign: Sign
    degree_in_sign: float = Field(ge=0, lt=30)
    house: int = Field(ge=1, le=12)
    speed_deg_per_day: float
    retrograde: bool  # speed < 0; Rahu/Ketu always true (rules nodes.always_retrograde)
    nakshatra: NakshatraPosition  # P1-09
    nakshatra_lord: Graha  # P1-09
    d9_rashi: Sign  # P1-10
    d1_dignity: Dignity  # P1-11
    d9_dignity: Dignity  # P1-11 (D9 signs for planet and dispositor)
    combust: bool  # P1-12
    vargottama: bool  # P1-10


class TimeInfo(_Strict):
    resolved_tz: str
    resolved_utc_offset: str = Field(pattern=r"^[+-]\d{2}:\d{2}(:\d{2})?$")
    utc_datetime: str
    offset_source: Literal["iana", "override_table"]


class Settings(_Strict):
    zodiac: Literal["sidereal"] = "sidereal"
    ayanamsa: Literal["lahiri"] = "lahiri"
    house_system: Literal["whole_sign"] = "whole_sign"
    node_type: Literal["mean", "true"]
    ephemeris_mode: Literal["moshier", "swiss_files"]
    rules_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")  # jyotish-rules file version


class Lagna(_Strict):
    longitude: float = Field(ge=0, lt=360)
    sign_index: int = Field(ge=1, le=12)
    sign: Sign
    degree_in_sign: float = Field(ge=0, lt=30)
    nakshatra: NakshatraPosition  # P1-09
    nakshatra_lord: Graha  # P1-09
    d9_rashi: Sign  # P1-10
    vargottama: bool  # P1-10


class House(_Strict):
    house: int = Field(ge=1, le=12)
    sign_index: int = Field(ge=1, le=12)
    sign: Sign


class Candidate(BaseModel):
    value: str
    from_local: str = Field(pattern=_LOCAL_TIME)
    to_local: str = Field(pattern=_LOCAL_TIME)
    share_of_window: Optional[float] = Field(default=None, ge=0, le=1)


class LagnaSensitivityOut(_Strict):
    window_minutes: Literal[15] = 15
    lagna_changes_within_window: bool
    candidates: list[Candidate] = Field(min_length=1)


class ChartResponse(_Strict):
    schema_version: Literal["0.2.0"] = SCHEMA_VERSION
    time: TimeInfo
    settings: Settings
    ayanamsa_deg: float
    lagna: Lagna
    houses: list[House] = Field(min_length=12, max_length=12)
    planets: list[Planet] = Field(min_length=9, max_length=9)
    lagna_sensitivity: LagnaSensitivityOut
    not_yet_provided: list[NotYetProvided]
