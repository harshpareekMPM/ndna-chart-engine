"""P1-02: chart request/response contract (JSON Schema) vs the pydantic models."""

from __future__ import annotations

import copy
import os
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError

from chart_engine.chart import build_chart_facts
from chart_engine.config import NodeType
from chart_engine.models import ChartRequest, ChartResponse, Planet, SCHEMA_VERSION

from conftest import FAKE_LAT, FAKE_LON, SCHEMA_PATH

VALID_REQUESTS = [
    {"date_of_birth": "2010-06-15", "time_of_birth": "09:03", "latitude": FAKE_LAT, "longitude": FAKE_LON},
    {"date_of_birth": "1990-01-01", "time_of_birth": "23:59", "latitude": -33.9, "longitude": 18.4, "tz": "Africa/Johannesburg"},
    {"date_of_birth": "1944-02-29", "time_of_birth": "00:00", "latitude": 19.0, "longitude": 72.8, "tz": "Asia/Kolkata"},
]


def _validator(schema: dict, definition: str) -> Draft202012Validator:
    return Draft202012Validator({**schema, "$ref": f"#/$defs/{definition}"}, format_checker=FormatChecker())


def test_schema_is_valid_draft_2020_12(chart_schema: dict) -> None:
    Draft202012Validator.check_schema(chart_schema)
    assert chart_schema["version"] == SCHEMA_VERSION
    assert chart_schema["$defs"]["chart_response"]["properties"]["schema_version"]["const"] == SCHEMA_VERSION


def test_schema_copy_matches_ndna_shared() -> None:
    # Optional: point NDNA_SHARED_SCHEMA at NDNA packages/shared/schemas/chart.schema.json.
    other = os.environ.get("NDNA_SHARED_SCHEMA")
    if not other:
        pytest.skip("NDNA_SHARED_SCHEMA not set")
    assert Path(other).read_bytes() == SCHEMA_PATH.read_bytes()


@pytest.mark.parametrize("payload", VALID_REQUESTS)
def test_valid_requests_pass_schema_and_model(chart_schema: dict, payload: dict) -> None:
    assert not list(_validator(chart_schema, "chart_request").iter_errors(payload))
    ChartRequest.model_validate(payload)


def test_tz_defaults_to_asia_kolkata(chart_schema: dict) -> None:
    assert chart_schema["$defs"]["chart_request"]["properties"]["tz"]["default"] == "Asia/Kolkata"
    assert ChartRequest.model_validate(VALID_REQUESTS[0]).tz == "Asia/Kolkata"


INVALID_REQUESTS = {
    "missing_birth_time": {"date_of_birth": "2010-06-15", "latitude": FAKE_LAT, "longitude": FAKE_LON},
    "null_birth_time": {"date_of_birth": "2010-06-15", "time_of_birth": None, "latitude": FAKE_LAT, "longitude": FAKE_LON},
    "bad_time": {"date_of_birth": "2010-06-15", "time_of_birth": "24:00", "latitude": FAKE_LAT, "longitude": FAKE_LON},
    "bad_date": {"date_of_birth": "2010-02-30", "time_of_birth": "09:03", "latitude": FAKE_LAT, "longitude": FAKE_LON},
    "lat_out_of_range": {"date_of_birth": "2010-06-15", "time_of_birth": "09:03", "latitude": 91, "longitude": FAKE_LON},
    "name_not_accepted": {"date_of_birth": "2010-06-15", "time_of_birth": "09:03", "latitude": FAKE_LAT, "longitude": FAKE_LON, "name": "Test Person"},
    "missing_place": {"date_of_birth": "2010-06-15", "time_of_birth": "09:03"},
}


@pytest.mark.parametrize("case", sorted(INVALID_REQUESTS))
def test_invalid_requests_rejected_by_schema_and_model(chart_schema: dict, case: str) -> None:
    payload = INVALID_REQUESTS[case]
    assert list(_validator(chart_schema, "chart_request").iter_errors(payload)), case
    with pytest.raises(ValidationError):
        ChartRequest.model_validate(payload)


def test_model_fields_match_schema_properties(chart_schema: dict) -> None:
    defs = chart_schema["$defs"]
    assert set(ChartRequest.model_fields) == set(defs["chart_request"]["properties"])
    assert set(ChartResponse.model_fields) == set(defs["chart_response"]["properties"])
    assert set(Planet.model_fields) == set(defs["planet"]["properties"])
    assert set(defs["chart_response"]["required"]) == set(ChartResponse.model_fields)


@pytest.mark.parametrize("payload", VALID_REQUESTS)
def test_real_response_validates_against_schema(chart_schema: dict, payload: dict) -> None:
    body = build_chart_facts(ChartRequest.model_validate(payload), node=NodeType.MEAN).model_dump(mode="json")
    errors = list(_validator(chart_schema, "chart_response").iter_errors(body))
    assert not errors, [e.message for e in errors]
    assert body["settings"]["node_type"] == "mean"
    assert body["settings"]["rules_version"] == "1.0.0"
    # Nakshatra, D9, dignity, combustion and vargottama are provided since schema 0.2.0.
    assert body["not_yet_provided"] == ["pre_1955_tz_override"]
    for planet in body["planets"]:
        for field in ("nakshatra", "nakshatra_lord", "d9_rashi", "d1_dignity", "d9_dignity", "combust", "vargottama"):
            assert planet[field] is not None, field
    for field in ("nakshatra", "nakshatra_lord", "d9_rashi", "vargottama"):
        assert body["lagna"][field] is not None, field


def test_schema_dignity_enum_covers_rule_labels(chart_schema: dict) -> None:
    from chart_engine.rules import load_rules

    rules = load_rules()
    labels = set(rules.dignity_precedence) - {"compound_relationship"} | set(rules.compound_labels.values())
    assert set(chart_schema["$defs"]["dignity"]["enum"]) == labels


def test_null_feature_fields_now_rejected(chart_schema: dict) -> None:
    good = build_chart_facts(ChartRequest.model_validate(VALID_REQUESTS[0]), node=NodeType.MEAN).model_dump(mode="json")
    validator = _validator(chart_schema, "chart_response")
    for field in ("nakshatra", "nakshatra_lord", "d9_rashi", "d1_dignity", "d9_dignity", "combust", "vargottama"):
        bad = copy.deepcopy(good)
        bad["planets"][0][field] = None
        assert list(validator.iter_errors(bad)), field
    bad = copy.deepcopy(good)
    bad["not_yet_provided"] = ["d9"]
    assert list(validator.iter_errors(bad))


def test_broken_response_rejected(chart_schema: dict) -> None:
    good = build_chart_facts(ChartRequest.model_validate(VALID_REQUESTS[0]), node=NodeType.MEAN).model_dump(mode="json")
    validator = _validator(chart_schema, "chart_response")
    for mutate in (
        lambda b: b["planets"].pop(),
        lambda b: b["planets"][0].update(graha="Pluto"),
        lambda b: b["time"].update(resolved_utc_offset="5:30"),
        lambda b: b["settings"].update(ayanamsa="raman"),
        lambda b: b.pop("lagna_sensitivity"),
        lambda b: b["planets"][0].update(d1_dignity="best_friend"),
        lambda b: b["planets"][0]["nakshatra"].update(pada=5),
        lambda b: b["lagna"].update(d9_rashi=None),
        lambda b: b["settings"].pop("rules_version"),
    ):
        bad = copy.deepcopy(good)
        mutate(bad)
        assert list(validator.iter_errors(bad))
