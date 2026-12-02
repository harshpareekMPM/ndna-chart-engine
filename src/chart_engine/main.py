"""FastAPI entry point for the chart engine.

Endpoints: ``GET /health``, ``GET /source`` (AGPL-3.0 section 13 source offer) and
``POST /chart`` (P1-13). Every response also carries an ``X-Source-Code`` header with the source URL.

``POST /chart`` needs ``Authorization: Bearer $CHART_ENGINE_TOKEN``. Errors never echo the request:
validation errors list field paths only, time errors give a fixed code (NDNA security checklist 2.1 / 2.3).

At startup the approved Jyotish rules file is loaded and validated; a missing or malformed file
stops the service (``RulesError``) instead of serving charts with unknown rules.

Privacy rule: birth data and names must never be written to logs.
Keep request bodies out of any logging added later.
"""

import hmac
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from chart_engine import __version__
from chart_engine.chart import build_chart_facts
from chart_engine.config import ConfigError, chart_token, ephemeris_settings, source_code_url
from chart_engine.models import ChartRequest
from chart_engine.rules import load_rules
from chart_engine.timezones import TimeResolutionError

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
    openapi_url=None,
)


def _error(status: int, code: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code, **extra})


@app.exception_handler(RequestValidationError)
async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    # FastAPI's default 422 echoes the submitted values (birth data): return field paths only.
    fields = sorted({".".join(str(p) for p in e.get("loc", ()) if p != "body") for e in exc.errors()})
    return _error(422, "invalid_request", fields=fields)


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


def require_token(authorization: str | None = Header(default=None)) -> None:
    token = chart_token()
    if token is None:
        raise HTTPException(status_code=503, detail="not_configured")
    if not authorization or not hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
        raise HTTPException(status_code=401, detail="unauthorized")


@app.exception_handler(HTTPException)
async def _http_error(_request: Request, exc: HTTPException) -> JSONResponse:
    return _error(exc.status_code, str(exc.detail))


@app.post("/chart", dependencies=[Depends(require_token)])
def chart(request: ChartRequest):
    """Chart facts for one birth (contract 0.2.0). Birth data is used only to compute and is never logged."""
    try:
        facts = build_chart_facts(request)
    except TimeResolutionError:
        return _error(422, "time_unresolvable")
    except ConfigError:
        return _error(503, "not_configured")
    return JSONResponse(facts.model_dump(mode="json"), headers={"Cache-Control": "no-store"})
