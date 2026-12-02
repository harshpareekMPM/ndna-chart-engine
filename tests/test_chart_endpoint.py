"""POST /chart (P1-13): auth, contract, privacy of errors. All birth data here is FAKE."""

from __future__ import annotations

import logging

import jsonschema
import pytest
from fastapi.testclient import TestClient

from chart_engine.main import app
from tests.conftest import FAKE_LAT, FAKE_LON

TOKEN = "k" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}
BODY = {"date_of_birth": "1990-01-01", "time_of_birth": "12:00", "latitude": FAKE_LAT, "longitude": FAKE_LON, "tz": "Asia/Kolkata"}

client = TestClient(app)


@pytest.fixture(autouse=True)
def _configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NODE_TYPE", "MEAN")
    monkeypatch.setenv("CHART_ENGINE_TOKEN", TOKEN)


def test_chart_matches_contract(chart_schema: dict) -> None:
    r = client.post("/chart", json=BODY, headers=AUTH)
    assert r.status_code == 200
    assert r.headers["Cache-Control"] == "no-store" and r.headers["X-License"] == "AGPL-3.0-or-later"
    doc = r.json()
    validator = jsonschema.Draft202012Validator({**chart_schema, "$ref": "#/$defs/chart_response"})
    assert not list(validator.iter_errors(doc))
    assert doc["time"]["resolved_utc_offset"] == "+05:30" and doc["settings"]["node_type"] == "mean"
    assert len(doc["planets"]) == 9 and len(doc["houses"]) == 12
    for key in ("date_of_birth", "time_of_birth", "latitude", "request"):  # the request is not echoed
        assert key not in doc


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer nope"}, {"Authorization": TOKEN}])
def test_requires_token(headers: dict) -> None:
    r = client.post("/chart", json=BODY, headers=headers)
    assert r.status_code == 401 and r.json() == {"error": "unauthorized"}


def test_auth_is_checked_before_validation() -> None:
    r = client.post("/chart", json={"date_of_birth": "garbage"})
    assert r.status_code == 401


def test_refuses_without_configured_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHART_ENGINE_TOKEN", "short")
    r = client.post("/chart", json=BODY, headers={"Authorization": "Bearer short"})
    assert r.status_code == 503 and r.json() == {"error": "not_configured"}


def test_missing_node_type_is_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NODE_TYPE")
    r = client.post("/chart", json=BODY, headers=AUTH)
    assert r.status_code == 503 and r.json() == {"error": "not_configured"}


def test_validation_errors_list_fields_only(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    bad = {**BODY, "date_of_birth": "1987-02-30", "latitude": 123.456, "name": "Fake Person"}
    r = client.post("/chart", json=bad, headers=AUTH)
    assert r.status_code == 422
    body = r.json()
    assert body["error"] == "invalid_request"
    assert set(body["fields"]) == {"date_of_birth", "latitude", "name"}
    for leak in ("1987-02-30", "123.456", "Fake Person"):
        assert leak not in r.text and leak not in caplog.text


def test_unknown_time_zone() -> None:
    r = client.post("/chart", json={**BODY, "tz": "Mars/Olympus"}, headers=AUTH)
    assert r.status_code == 422 and r.json() == {"error": "time_unresolvable"}


def test_nonexistent_local_time_in_dst_zone() -> None:
    # 02:30 on the spring-forward night does not exist in New York
    r = client.post("/chart", json={**BODY, "date_of_birth": "2021-03-14", "time_of_birth": "02:30", "tz": "America/New_York"}, headers=AUTH)
    assert r.status_code == 422 and r.json() == {"error": "time_unresolvable"}


def test_war_time_offset_from_iana() -> None:
    r = client.post("/chart", json={**BODY, "date_of_birth": "1943-06-01"}, headers=AUTH)
    assert r.status_code == 200
    doc = r.json()
    assert doc["time"]["resolved_utc_offset"] == "+06:30"
    assert "pre_1955_tz_override" in doc["not_yet_provided"]


def test_no_openapi_or_docs() -> None:
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404
