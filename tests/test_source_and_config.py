import pytest
from fastapi.testclient import TestClient

from chart_engine.config import DEFAULT_SOURCE_CODE_URL, ephemeris_settings
from chart_engine.main import app

client = TestClient(app)


def test_source_endpoint_offers_agpl_source(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SOURCE_CODE_URL", raising=False)
    body = client.get("/source").json()
    assert body["license"] == "AGPL-3.0-or-later"
    assert body["source_url"] == DEFAULT_SOURCE_CODE_URL


def test_source_url_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOURCE_CODE_URL", "https://example.org/src")
    assert client.get("/source").json()["source_url"] == "https://example.org/src"


def test_every_response_has_source_header() -> None:
    for path in ("/health", "/source", "/does-not-exist"):
        response = client.get(path)
        assert response.headers["X-Source-Code"]
        assert response.headers["X-License"] == "AGPL-3.0-or-later"


def test_moshier_is_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SE_EPHE_PATH", raising=False)
    assert ephemeris_settings().mode == "moshier"


def test_se_ephe_path_used_when_set(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SE_EPHE_PATH", str(tmp_path))
    settings = ephemeris_settings()
    assert settings.mode == "swiss_files"
    assert settings.ephe_path == str(tmp_path)


def test_bad_se_ephe_path_fails_loudly(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SE_EPHE_PATH", str(tmp_path / "missing"))
    with pytest.raises(RuntimeError):
        ephemeris_settings()


def test_pyswisseph_importable() -> None:
    # Import check only; no positions are computed (no astrology yet).
    import swisseph as swe

    assert swe.version
