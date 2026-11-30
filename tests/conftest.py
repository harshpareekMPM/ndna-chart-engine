"""Shared test helpers.

All birth data in these tests is FAKE (made-up dates, times and round-number places), never
real people. Do not add real birth data here.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "chart.schema.json"

# Fake sample place (round numbers, central India) and date used across tests.
FAKE_LAT = 23.0
FAKE_LON = 77.0


@pytest.fixture(scope="session")
def chart_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # Tests choose ephemeris mode and node type explicitly; never inherit them from the shell.
    monkeypatch.delenv("SE_EPHE_PATH", raising=False)
    monkeypatch.delenv("NODE_TYPE", raising=False)
