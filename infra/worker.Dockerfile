# Hosted Wiretrace worker: runs curated scenarios only (WIRETRACE_WORKER_MODE=hosted).
# Kiro CLI comes from the official installer; the operator signs it in once
# (docker compose exec wiretrace-worker kiro-cli login --use-device-flow). The sign-in lives in the
# /home/worker volume; the binary lives in /usr/local/bin so rebuilds update it.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates unzip \
 && rm -rf /var/lib/apt/lists/*
RUN mkdir -p /tmp/kiro-install && HOME=/tmp/kiro-install bash -c "curl -fsSL https://cli.kiro.dev/install | bash" \
 && cp -a /tmp/kiro-install/.local/bin/. /usr/local/bin/ && rm -rf /tmp/kiro-install && kiro-cli --version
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
ENV PATH="/app/.venv/bin:$PATH" WIRETRACE_WORKER_MODE=hosted \
    WIRETRACE_SCENARIO_CATALOG=/app/examples/catalog/scenarios.json WIRETRACE_HOME=/home/worker/.wiretrace
CMD ["wiretrace", "runner"]
