"""Assemble the chart facts into a ``ChartResponse``.

Not exposed over HTTP yet: ``POST /chart`` is task P1-13.

Rule data (nakshatra lords, D9, dignity, combustion, node settings) comes only from the approved
rules file (``chart_engine.rules``). The configured ``NODE_TYPE`` must equal the rules'
``nodes.type``; a mismatch is a ``ConfigError`` (checked on every chart, because the service
itself must still start without ``NODE_TYPE`` for ``/health`` and ``/source``).

Privacy: nothing here logs; exceptions never include birth data.
"""

from __future__ import annotations

from datetime import date, time

from chart_engine.config import ConfigError, EphemerisSettings, NodeType, node_type as configured_node_type
from chart_engine.ephemeris import graha_positions, sidereal_ascendant
from chart_engine.houses import degree_in_sign, house_of, sign_index, sign_name, whole_sign_houses
from chart_engine.jyotish import (
    d9_degree_in_sign,
    dignity,
    is_combust,
    nakshatra_of,
    navamsa_sign,
)
from chart_engine.models import (
    Candidate,
    ChartRequest,
    ChartResponse,
    House,
    Lagna,
    LagnaSensitivityOut,
    NakshatraPosition,
    Planet,
    Settings,
    TimeInfo,
)
from chart_engine.rules import NODES, Rules, load_rules
from chart_engine.sensitivity import lagna_sensitivity
from chart_engine.timezones import load_zone, resolve_local_time

NOT_YET_PROVIDED = ["pre_1955_tz_override"]


def check_node_type(node: NodeType, rules: Rules) -> None:
    """The configured node type must match the approved rules (``nodes.type``)."""
    if node.value != rules.node_type:
        raise ConfigError(
            f"NODE_TYPE={node.value.upper()} does not match the approved rules "
            f"(jyotish-rules {rules.version}: nodes.type={rules.node_type})"
        )


def _nakshatra(longitude: float, rules: Rules) -> tuple[NakshatraPosition, str]:
    n = nakshatra_of(longitude, rules)
    return NakshatraPosition(index=n.index, name=n.name, name_hi=n.name_hi, pada=n.pada), n.lord


def build_chart_facts(
    request: ChartRequest,
    *,
    node: NodeType | None = None,
    settings: EphemerisSettings | None = None,
) -> ChartResponse:
    rules = load_rules()
    node = node if node is not None else configured_node_type()
    check_node_type(node, rules)

    hh, mm = (int(x) for x in request.time_of_birth.split(":"))
    resolved = resolve_local_time(date.fromisoformat(request.date_of_birth), time(hh, mm), request.tz)
    positions = graha_positions(resolved.utc, node=node, settings=settings)
    asc = sidereal_ascendant(resolved.utc, request.latitude, request.longitude)
    lagna_sign = sign_index(asc)
    sens = lagna_sensitivity(resolved.utc, request.latitude, request.longitude)
    zone = load_zone(request.tz)

    d1_signs = {p.graha: sign_index(p.longitude) for p in positions.grahas}
    d9_signs = {p.graha: navamsa_sign(p.longitude) for p in positions.grahas}
    sun = positions.by_name("Sun")

    planets = []
    for p in positions.grahas:
        s = d1_signs[p.graha]
        retrograde = True if (p.graha in NODES and rules.nodes_always_retrograde) else p.speed < 0
        nak, nak_lord = _nakshatra(p.longitude, rules)
        planets.append(
            Planet(
                graha=p.graha,
                longitude=p.longitude,
                sign_index=s,
                sign=sign_name(s),
                degree_in_sign=degree_in_sign(p.longitude),
                house=house_of(s, lagna_sign),
                speed_deg_per_day=p.speed,
                retrograde=retrograde,
                nakshatra=nak,
                nakshatra_lord=nak_lord,
                d9_rashi=sign_name(d9_signs[p.graha]),
                d1_dignity=dignity(p.graha, s, degree_in_sign(p.longitude), d1_signs, rules),
                d9_dignity=dignity(p.graha, d9_signs[p.graha], d9_degree_in_sign(p.longitude), d9_signs, rules),
                combust=is_combust(p.graha, p.longitude, sun.longitude, retrograde, rules),
                vargottama=d9_signs[p.graha] == s,
            )
        )

    lagna_nak, lagna_nak_lord = _nakshatra(asc, rules)
    lagna_d9 = navamsa_sign(asc)
    return ChartResponse(
        time=TimeInfo(
            resolved_tz=resolved.tz_name,
            resolved_utc_offset=resolved.utc_offset_str,
            utc_datetime=resolved.utc.isoformat().replace("+00:00", "Z"),
            offset_source=resolved.offset_source,
        ),
        settings=Settings(
            node_type=positions.node_type.value, ephemeris_mode=positions.mode, rules_version=rules.version
        ),
        ayanamsa_deg=positions.ayanamsa,
        lagna=Lagna(
            longitude=asc,
            sign_index=lagna_sign,
            sign=sign_name(lagna_sign),
            degree_in_sign=degree_in_sign(asc),
            nakshatra=lagna_nak,
            nakshatra_lord=lagna_nak_lord,
            d9_rashi=sign_name(lagna_d9),
            vargottama=lagna_d9 == lagna_sign,
        ),
        houses=[House(house=h, sign_index=s, sign=sign_name(s)) for h, s in whole_sign_houses(lagna_sign)],
        planets=planets,
        lagna_sensitivity=LagnaSensitivityOut(
            lagna_changes_within_window=sens.lagna_changes_within_window,
            candidates=[
                Candidate(
                    value=sign_name(c["sign_index"]),
                    from_local=c["from_local"],
                    to_local=c["to_local"],
                    share_of_window=c["share_of_window"],
                )
                for c in sens.candidates(zone)
            ],
        ),
        not_yet_provided=list(NOT_YET_PROVIDED),
    )
