# The hub, for the NAS. Build from this folder: docker build -t pics-hub .
# Works on arm64 (Raspberry Pi 4/5) and amd64 without a compiler: every native dependency ships a wheel.

FROM oven/bun:1 AS web
WORKDIR /app/web
COPY web/package.json web/bun.lock ./
RUN bun install --frozen-lockfile
COPY web/ ./
RUN bun run build

FROM python:3.12-slim-bookworm
# exiftool: the hub reads the JPEG embedded in a RAW (analysis/preview.py open_embedded) when a shared photo kept only its RAW
RUN apt-get update && apt-get install -y --no-install-recommends libimage-exiftool-perl \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv

WORKDIR /app/server
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY server/pyproject.toml server/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY server/ ./
RUN uv sync --frozen --no-dev
# Same layout as the repo (server/ next to web/build), which is where pics/web.py looks
COPY --from=web /app/web/build /app/web/build

RUN useradd --system --uid 10001 pics && mkdir /data && chown pics /data
USER pics
ENV HUB_HOST=0.0.0.0 HUB_PORT=8000 HUB_DATA_DIR=/data PATH="/app/server/.venv/bin:$PATH"
VOLUME /data
# 8000: the owner app (everything). 8001: the guest surface a tunnel points at (HUB_PUBLIC_PORT).
EXPOSE 8000 8001
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/auth/me'); u.urlopen('http://127.0.0.1:8001/api/discoverable')"
CMD ["pics", "hub"]
