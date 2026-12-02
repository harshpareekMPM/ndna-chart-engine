# ndna-chart-engine (AGPL-3.0-or-later) for Google Cloud Run.
# Required env at deploy time: NODE_TYPE (MEAN for rules v1) and CHART_ENGINE_TOKEN (from Secret Manager).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY schemas ./schemas
RUN pip install . && useradd --create-home --uid 10001 engine
USER engine

# Cloud Run provides $PORT. No access log: request lines are fine, but keep logs minimal by default.
CMD ["sh", "-c", "uvicorn chart_engine.main:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
