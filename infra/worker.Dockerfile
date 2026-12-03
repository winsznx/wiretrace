# Hosted Wiretrace worker: runs curated scenarios only (WIRETRACE_WORKER_MODE=hosted).
# Kiro CLI is installed from the official installer and must be authenticated by the operator.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates unzip \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
RUN useradd --system --uid 10002 --home /home/worker --create-home worker
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY services/runner/pyproject.toml services/runner/pyproject.toml
COPY services/api/pyproject.toml services/api/pyproject.toml
COPY services/runner/src services/runner/src
COPY services/api/src services/api/src
RUN uv sync --frozen --no-dev --package wiretrace-runner && chown -R worker /app
COPY examples/catalog examples/catalog
USER worker
RUN curl -fsSL https://cli.kiro.dev/install | bash
ENV PATH="/home/worker/.local/bin:/app/.venv/bin:$PATH" WIRETRACE_WORKER_MODE=hosted \
    WIRETRACE_SCENARIO_CATALOG=/app/examples/catalog/scenarios.json WIRETRACE_HOME=/home/worker/.wiretrace
CMD ["wiretrace", "runner"]
