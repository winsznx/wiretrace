# Wiretrace API. Non-root, migrations run at start, no Docker socket and no host home mounted.
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY services/runner/pyproject.toml services/runner/pyproject.toml
COPY services/api/pyproject.toml services/api/pyproject.toml
COPY services/runner/src services/runner/src
COPY services/api/src services/api/src
RUN uv sync --frozen --no-dev --package wiretrace-api
COPY services/api/alembic.ini services/api/alembic.ini
COPY services/api/alembic services/api/alembic
COPY examples/catalog examples/catalog
RUN useradd --system --uid 10001 --home /home/wiretrace --create-home wiretrace \
 && mkdir -p /data/artifacts && chown -R wiretrace /data
USER wiretrace
ENV PATH="/app/.venv/bin:$PATH" WIRETRACE_SCENARIO_CATALOG=/app/examples/catalog/scenarios.json ARTIFACT_DIR=/data/artifacts
EXPOSE 8000
CMD ["sh", "-c", "alembic -c services/api/alembic.ini upgrade head && exec uvicorn wiretrace_api.asgi:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*' --no-access-log"]
