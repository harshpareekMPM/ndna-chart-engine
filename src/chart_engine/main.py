"""FastAPI entry point for the chart engine.

Endpoints so far: ``GET /health`` and ``GET /source`` (AGPL-3.0 section 13 source offer).
Every response also carries an ``X-Source-Code`` header with the source URL.
No chart endpoint and no astrology yet.

Privacy rule: birth data and names must never be written to logs.
Keep request bodies out of any logging added later.
"""

from fastapi import FastAPI, Request

from chart_engine import __version__
from chart_engine.config import ephemeris_settings, source_code_url

LICENSE_ID = "AGPL-3.0-or-later"

app = FastAPI(
    title="ndna-chart-engine",
    version=__version__,
    docs_url=None,  # keep API docs off by default; enable deliberately per environment later
    redoc_url=None,
)


@app.middleware("http")
async def add_source_header(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Source-Code"] = source_code_url()
    response.headers["X-License"] = LICENSE_ID
    return response


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check. Returns no data about users or charts."""
    return {"status": "ok"}


@app.get("/source")
def source() -> dict[str, str]:
    """Where network users can obtain the Corresponding Source (AGPL-3.0 section 13)."""
    return {
        "name": "ndna-chart-engine",
        "version": __version__,
        "license": LICENSE_ID,
        "source_url": source_code_url(),
        "ephemeris": "Swiss Ephemeris (c) Astrodienst AG, used under AGPL-3.0",
        "ephemeris_mode": ephemeris_settings().mode,
    }
