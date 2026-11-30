"""Chart assembly with P1-09..P1-12 facts, node rules and the NODE_TYPE / rules check.

All births here are FAKE (made-up dates and round-number places).
"""

from __future__ import annotations

import logging
from datetime import date, time

import pytest

from chart_engine.chart import build_chart_facts
from chart_engine.config import ConfigError, NodeType
from chart_engine.ephemeris import graha_positions
from chart_engine.houses import SIGNS
from chart_engine.jyotish import d9_degree_in_sign, dignity, is_combust, nakshatra_of, navamsa_sign
from chart_engine.models import ChartRequest
from chart_engine.timezones import resolve_local_time

from conftest import FAKE_LAT, FAKE_LON

FAKE_BIRTHS = [
    ChartRequest(date_of_birth="2010-06-15", time_of_birth="09:03", latitude=FAKE_LAT, longitude=FAKE_LON),
    ChartRequest(date_of_birth="1987-11-02", time_of_birth="18:40", latitude=19.0, longitude=73.0),
    ChartRequest(date_of_birth="2001-03-21", time_of_birth="04:15", latitude=28.0, longitude=77.0),
    ChartRequest(date_of_birth="1999-08-11", time_of_birth="12:00", latitude=13.0, longitude=80.0),  # near new moon
]


def S(index: int) -> str:
    return SIGNS[index - 1]


@pytest.mark.parametrize("req", FAKE_BIRTHS)
def test_planet_facts_follow_the_rule_functions(req: ChartRequest) -> None:
    chart = build_chart_facts(req, node=NodeType.MEAN)
    d1 = {p.graha: p.sign_index for p in chart.planets}
    d9 = {p.graha: navamsa_sign(p.longitude) for p in chart.planets}
    sun = next(p for p in chart.planets if p.graha == "Sun")
    for p in chart.planets:
        nak = nakshatra_of(p.longitude)
        assert (p.nakshatra.index, p.nakshatra.name, p.nakshatra.name_hi, p.nakshatra.pada) == (
            nak.index, nak.name, nak.name_hi, nak.pada,
        )
        assert p.nakshatra_lord == nak.lord
        assert p.d9_rashi == S(d9[p.graha])
        assert p.vargottama is (p.sign_index == d9[p.graha])
        assert p.d1_dignity == dignity(p.graha, p.sign_index, p.degree_in_sign, d1)
        assert p.d9_dignity == dignity(p.graha, d9[p.graha], d9_degree_in_sign(p.longitude), d9)
        assert p.combust is is_combust(p.graha, p.longitude, sun.longitude, p.retrograde)
    for never in ("Sun", "Rahu", "Ketu"):
        assert next(p for p in chart.planets if p.graha == never).combust is False


@pytest.mark.parametrize("req", FAKE_BIRTHS)
def test_lagna_facts(req: ChartRequest) -> None:
    lagna = build_chart_facts(req, node=NodeType.MEAN).lagna
    nak = nakshatra_of(lagna.longitude)
    assert (lagna.nakshatra.index, lagna.nakshatra.pada, lagna.nakshatra_lord) == (nak.index, nak.pada, nak.lord)
    assert lagna.d9_rashi == S(navamsa_sign(lagna.longitude))
    assert lagna.vargottama is (lagna.sign == lagna.d9_rashi)


@pytest.mark.parametrize("req", FAKE_BIRTHS)
def test_nodes_always_retrograde_but_keep_real_speed(req: ChartRequest) -> None:
    chart = build_chart_facts(req, node=NodeType.MEAN)
    resolved = resolve_local_time(
        date.fromisoformat(req.date_of_birth), time(*map(int, req.time_of_birth.split(":"))), req.tz
    )
    raw = graha_positions(resolved.utc, node=NodeType.MEAN)
    for p in chart.planets:
        assert p.speed_deg_per_day == raw.by_name(p.graha).speed
        if p.graha in ("Rahu", "Ketu"):
            assert p.retrograde is True
        else:
            assert p.retrograde is (p.speed_deg_per_day < 0)


def test_new_moon_chart_has_combust_moon() -> None:
    chart = build_chart_facts(FAKE_BIRTHS[3], node=NodeType.MEAN)
    moon = next(p for p in chart.planets if p.graha == "Moon")
    assert moon.combust is True


def test_output_is_deterministic() -> None:
    a = build_chart_facts(FAKE_BIRTHS[1], node=NodeType.MEAN).model_dump(mode="json")
    b = build_chart_facts(FAKE_BIRTHS[1], node=NodeType.MEAN).model_dump(mode="json")
    assert a == b


def test_node_type_must_match_rules() -> None:
    with pytest.raises(ConfigError, match="nodes.type"):
        build_chart_facts(FAKE_BIRTHS[0], node=NodeType.TRUE)


def test_node_type_from_env_checked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NODE_TYPE", "TRUE")
    with pytest.raises(ConfigError, match="nodes.type"):
        build_chart_facts(FAKE_BIRTHS[0])
    monkeypatch.setenv("NODE_TYPE", "MEAN")
    assert build_chart_facts(FAKE_BIRTHS[0]).settings.node_type == "mean"


def test_node_type_still_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NODE_TYPE", raising=False)
    with pytest.raises(ConfigError, match="NODE_TYPE is not set"):
        build_chart_facts(FAKE_BIRTHS[0])


def test_rules_version_in_settings() -> None:
    assert build_chart_facts(FAKE_BIRTHS[0], node=NodeType.MEAN).settings.rules_version == "1.0.0"


def test_building_a_chart_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        build_chart_facts(FAKE_BIRTHS[2], node=NodeType.MEAN)
    assert not caplog.records
