# ndna-chart-engine (AGPL-3.0-or-later) for Google Cloud Run.
# Required env at deploy time: NODE_TYPE (MEAN for rules v1) and CHART_ENGINE_TOKEN (from Secret Manager).

# --- build stage: pyswisseph ships as C source, so wheels are compiled here (needs gcc) ---
FROM python:3.12-slim AS build
ENV PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip wheel --wheel-dir /wheels .

# --- runtime stage: only the finished wheels, no compiler ---
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY --from=build /wheels /wheels
RUN pip install --no-index --find-links=/wheels ndna-chart-engine && rm -rf /wheels \
 && useradd --create-home --uid 10001 engine
COPY schemas ./schemas
USER engine

# Cloud Run provides $PORT.
CMD ["sh", "-c", "uvicorn chart_engine.main:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
