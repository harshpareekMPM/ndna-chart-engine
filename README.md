# ndna-chart-engine

A small HTTP/JSON service that will calculate Vedic charts: all 9 grahas (sidereal, Lahiri),
Lagna, whole-sign houses, D9, nakshatra + pada, dignity, retrograde, combustion, vargottama,
historical time-zone resolution and a Lagna sensitivity check. It is used over HTTP by the
NDNA web app, which is a separate, private program.

## Status: skeleton only
- Endpoints: `GET /health` → `{"status":"ok"}`, `GET /source` (licence + source URL).
- **No astrology is implemented yet.** Astrology rules (dignity, combustion orbs, node type,
  navamsa method, etc.) must come from astrologer-signed-off tables and are never invented.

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
| `SE_EPHE_PATH` | Optional directory with `.se1` files; unset = Moshier |

## Layout
```
LICENSE                              AGPL-3.0 full text
pyproject.toml
src/chart_engine/main.py             FastAPI app (/health, /source, X-Source-Code header)
src/chart_engine/config.py           Ephemeris mode + source URL from env
tests/
.github/workflows/ci.yml
```
