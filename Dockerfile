# syntax=docker/dockerfile:1
# ServeCheck in one container: the FastAPI backend, serving the built frontend.
#
#   docker build -t servecheck .
#   docker build --build-arg EXTRAS=aws -t servecheck:aws .   # with the AWS price provider (boto3)

# The built UI is static files, the same for every platform: build it once, natively, even for an arm64 image.
FROM --platform=$BUILDPLATFORM oven/bun:1.4 AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/bun.lock ./
RUN bun install --frozen-lockfile
COPY frontend/ ./
RUN bun run build

FROM python:3.12-slim AS backend
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
# git installs ServeRoofline, which is pinned to a commit on GitHub (it is not on PyPI).
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
ARG EXTRAS=""
# The venv must use the image's own Python, which the runtime stage also has (pyproject asks for uv's own).
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON_PREFERENCE=only-system
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project ${EXTRAS:+--extra $EXTRAS}
COPY backend/ ./
RUN uv sync --frozen --no-dev --no-editable ${EXTRAS:+--extra $EXTRAS}

FROM python:3.12-slim
LABEL org.opencontainers.image.title="ServeCheck" \
      org.opencontainers.image.description="Pick the cheapest GPU that meets an LLM serving latency target." \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.source="https://github.com/zackyalgiffari/servecheck"
RUN useradd --create-home --uid 10001 servecheck && mkdir /data && chown servecheck /data
COPY --from=backend /opt/venv /opt/venv
COPY --from=frontend /app/frontend/dist /app/frontend/dist
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    SERVECHECK_FRONTEND_DIST=/app/frontend/dist \
    SERVECHECK_DATA_DIR=/data \
    PORT=8000
# Prices and Hugging Face configs are cached here; mount a volume to keep them across restarts.
VOLUME ["/data"]
USER servecheck
WORKDIR /home/servecheck
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/health', timeout=4)"]
CMD ["sh", "-c", "exec servecheck serve --host 0.0.0.0 --port \"$PORT\""]
