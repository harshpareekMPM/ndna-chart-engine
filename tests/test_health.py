from fastapi.testclient import TestClient

from chart_engine.main import app

client = TestClient(app)


def test_health_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_no_chart_endpoint_yet() -> None:
    # No astrology yet. Replace this guard with real endpoint tests when POST /chart lands.
    response = client.post("/chart", json={})
    assert response.status_code == 404
