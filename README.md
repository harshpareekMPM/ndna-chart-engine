# ndna-chart-engine

A small HTTP/JSON service that will calculate Vedic charts: all 9 grahas (sidereal, Lahiri),
Lagna, whole-sign houses, D9, nakshatra + pada, dignity, retrograde, combustion, vargottama,
historical time-zone resolution and a Lagna sensitivity check. It is used over HTTP by the
NDNA web app, which is a separate, private program.

## Status: chart facts in progress (no chart endpoint yet)
- Endpoints: `GET /health` → `{"status":"ok"}`, `GET /source` (licence + source URL).
- Built and served by `POST /chart` (token-protected, see below): IANA time-zone resolution with the resolved
  UTC offset, sidereal Lahiri positions of the 9 grahas (longitude, speed, retrograde), Lagna,
  whole-sign houses, planet → house, the ±15 min Lagna sensitivity check, and (contract 0.2.0)
  nakshatra + pada + nakshatra lord, D9 navamsa, vargottama, D1/D9 dignity and combustion.
- **Not built yet:** the verified pre-1955 time-zone override table (listed in
  `not_yet_provided` as `pre_1955_tz_override`). Until then pre-1955 births use IANA offsets
  (including 1942–45 war time), which can be wrong for Bombay / Calcutta local time.
- Supported dates: 1800-01-01 to 2399-12-31 (UTC); other dates are rejected.
- Contract: [`schemas/chart.schema.json`](schemas/chart.schema.json) (JSON Schema 2020-12), an
  identical copy of the NDNA shared schema; `src/chart_engine/models.py` mirrors it.

## Astrology rules (data, not code)
- Every rule value (sign lords, nakshatra lords, exaltation/debilitation, moolatrikona, own
  signs, friendships, combustion orbs, node settings) comes from
  [`src/chart_engine/data/jyotish-rules-v1.json`](src/chart_engine/data/jyotish-rules-v1.json),
  approved by the NDNA owner (v1.0.0, 30 Nov 2026); its version is returned as
  `settings.rules_version`. Nakshatra display names come from `data/nakshatra-names.json`
  (NDNA DESIGN.md §2). Both are loaded once and validated; the service refuses to start if they
  are missing or malformed. Textual rules (e.g. the D9 formula) are pinned: if a new rules file
  changes their wording, loading fails until the code is updated.
- Boundaries: nakshatra, pada and navamsa edges are computed exactly (rational arithmetic); a
  longitude exactly on an edge belongs to the later division.
- Dignity: first match in `dignity_precedence` (exalted → debilitated → moolatrikona → own →
  compound relationship with the sign lord, `great_friend` … `great_enemy`). Exaltation is by sign,
  so e.g. Moon anywhere in Taurus is `exalted`.
- **D9 dignity assumption:** the D9 sign of the planet and the D9 sign of its dispositor are used
  (temporal friendship counted in the D9). For the moolatrikona degree range in the D9 we use the
  degree inside the D9 sign (position within the navamsa × 9). The rules file does not say this
  explicitly; it awaits astrologer confirmation.
- Combustion: angular distance to the Sun ≤ orb, retrograde orbs for Mercury/Venus; Sun, Rahu,
  Ketu never combust. Computed in D1 only.
- Nodes: Rahu/Ketu are reported `retrograde: true` (rules `nodes.always_retrograde`); their
  computed speed is still reported unchanged.
- `NODE_TYPE` must equal the rules' `nodes.type` (`mean` in v1). This is checked for every chart
  (`ConfigError` on mismatch) rather than at startup, so `/health` and `/source` still work without
  `NODE_TYPE`; `POST /chart` (P1-13) checks it on every request (503 `not_configured` if unset).

## Licence & source
- This program is free software, licensed under the **GNU Affero General Public License v3.0
  or later** (`AGPL-3.0-or-later`). The full text is in [`LICENSE`](LICENSE).
- It uses the **Swiss Ephemeris**, © Astrodienst AG, Switzerland, via
  [pyswisseph](https://github.com/astrorigin/pyswisseph), under the AGPL.
- **Source for network users (AGPL §13):** anyone interacting with this service over a network
  can get its complete source at **<https://github.com/harshpareekMPM/ndna-chart-engine>**.
  The running service advertises this URL at `GET /source` and in the `X-Source-Code` header of
  every response (default is the URL above; override with the `SOURCE_CODE_URL` environment variable, e.g. to
  point at the exact commit that is deployed).
- Never copy code from third-party astrology plugins or software whose licence is unknown.

## Ephemeris data
- **Default: Moshier mode** (built into Swiss Ephemeris; no data files needed).
- Optional: set `SE_EPHE_PATH` to a directory containing Swiss Ephemeris `.se1` files for the
  higher-precision file-based ephemeris. The `ephe/` directory and `*.se1` files are gitignored;
  download them separately from Astrodienst under their licence terms.
- If `SE_EPHE_PATH` is set but missing, the service fails loudly instead of silently falling back.

## Privacy
Birth data and names must never be logged or sent to other services.

## Run locally (Windows, Python 3.10+)
```bash
python -m venv .venv
.venv/Scripts/python -m pip install --upgrade pip   # bundled pip 21.x cannot install pyproject packages in editable mode
.venv/Scripts/python -m pip install -e ".[dev]"     # macOS/Linux: .venv/bin/python
.venv/Scripts/python -m pytest
.venv/Scripts/python -m uvicorn chart_engine.main:app --reload   # http://127.0.0.1:8000/health
```

## Configuration (environment variables)
| Name | Meaning |
|---|---|
| `SOURCE_CODE_URL` | Public URL of this repository (AGPL §13 source offer) |
| `SE_EPHE_PATH` | Optional directory with `.se1` files; unset = Moshier. In file mode a missing file is an error (no silent Moshier fallback) |
| `NODE_TYPE` | **Required** for chart calculations: `MEAN` or `TRUE` lunar node for Rahu (Ketu = Rahu + 180°). No default; must match the rules' `nodes.type` (`MEAN` for rules v1) |
| `CHART_ENGINE_TOKEN` | **Required** for `POST /chart`: shared secret (≥ 24 chars); callers send `Authorization: Bearer <token>`. Without it `/chart` answers 503 |

Test-only: `TEST_SE_EPHE_PATH` (directory with `.se1` files; enables the file-mode tests) and
`NDNA_SHARED_SCHEMA` (path to NDNA's copy of the schema; checks the two copies are identical),
`NDNA_RULES_FILE` (path to NDNA `docs/rules/jyotish-rules-v1.json`; checks the packaged copy is identical).

## Layout
```
LICENSE                              AGPL-3.0 full text
pyproject.toml
src/chart_engine/main.py             FastAPI app (/health, /source, POST /chart, X-Source-Code header)
src/chart_engine/config.py           Ephemeris mode, NODE_TYPE, source URL from env
src/chart_engine/timezones.py        Local time + IANA zone -> UTC + resolved offset
src/chart_engine/ephemeris.py        Swiss Ephemeris wrapper: 9 grahas, ayanamsa, Lagna
src/chart_engine/houses.py           Signs, whole-sign houses, planet -> house
src/chart_engine/sensitivity.py      Lagna sensitivity (±15 min)
src/chart_engine/rules.py            Loads + validates the approved rules data (once)
src/chart_engine/jyotish.py          Nakshatra/pada/lord, D9, vargottama, dignity, combustion
src/chart_engine/data/               jyotish-rules-v1.json, nakshatra-names.json (package data)
src/chart_engine/models.py           Pydantic models mirroring the schema
src/chart_engine/chart.py            Assembles the chart facts built so far
schemas/chart.schema.json            Request/response contract (JSON Schema)
tests/
.github/workflows/ci.yml
```
