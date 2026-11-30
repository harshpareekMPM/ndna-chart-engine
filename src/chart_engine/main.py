"""FastAPI entry point for the chart engine.

Endpoints so far: ``GET /health`` and ``GET /source`` (AGPL-3.0 section 13 source offer).
Every response also carries an ``X-Source-Code`` header with the source URL.
No chart endpoint yet (POST /chart is task P1-13).

At startup the approved Jyotish rules file is loaded and validated; a missing or malformed file
stops the service (``RulesError``) instead of serving charts with unknown rules.

Privacy rule: birth data and names must never be written to logs.
Keep request bodies out of any logging added later.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from chart_engine import __version__
from chart_engine.config import ephemeris_settings, source_code_url
from chart_engine.rules import load_rules

LICENSE_ID = "AGPL-3.0-or-later"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    load_rules()  # fail loudly at startup if the rules data is missing or invalid
    yield


app = FastAPI(
    lifespan=lifespan,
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
