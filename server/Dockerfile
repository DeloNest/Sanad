# syntax=docker/dockerfile:1
FROM --platform=$BUILDPLATFORM node:22-slim AS web-builder
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# بناء جسر واتساب المباشر (Baileys v7) بنفس معمارية الحاوية الهدف (amd64 / arm64)
FROM node:22-slim AS bridge-builder
WORKDIR /bridge
COPY bridge/whatsapp/package.json bridge/whatsapp/package-lock.json ./
RUN npm ci --omit=dev
COPY bridge/whatsapp/server.mjs ./

FROM ghcr.io/astral-sh/uv:0.13.8 AS uv

FROM python:3.12-slim AS builder
WORKDIR /app
COPY --from=uv /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy

COPY server/pyproject.toml server/uv.lock server/README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY server/app ./app
RUN uv sync --frozen --no-dev

FROM python:3.12-slim AS runner
LABEL org.opencontainers.image.title="Sanad" \
      org.opencontainers.image.description="Self-hosted personal assistant" \
      org.opencontainers.image.source="https://github.com/DeloNest/Sanad" \
      org.opencontainers.image.icon="https://raw.githubusercontent.com/DeloNest/Sanad/main/web/public/icon-512.png" \
      io.casaos.icon="https://raw.githubusercontent.com/DeloNest/Sanad/main/web/public/icon-512.png"
WORKDIR /app

# مكتبات النظام الأساسية اللازمة لتشغيل محرك Playwright Node وجسر واتساب المباشر داخل python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    libatomic1 \
    libstdc++6 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd -g 10001 secretary && \
    useradd -u 10001 -g secretary -s /bin/false -m secretary && \
    mkdir -p /data /exports /tmp /web/dist /app/bridge/whatsapp && \
    chown -R 10001:10001 /data /exports /tmp /web /app/bridge

COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/app /app/app
COPY --from=web-builder /web/dist /web/dist
COPY --from=bridge-builder /usr/local/bin/node /usr/local/bin/node
COPY --from=bridge-builder /bridge /app/bridge/whatsapp
COPY server/alembic.ini /app/
COPY server/alembic /app/alembic/
COPY server/config /app/config/

ENV PATH="/app/.venv/bin:$PATH"
ENV HOME="/tmp"
ENV PYTHONUNBUFFERED=1
ENV EMBEDDED_WORKER=true
ENV AUTO_INIT_DB=true
ENV SANAD_WA_BRIDGE_DIR="/app/bridge/whatsapp"

USER 10001:10001

# فحص ذاتي إلزامي وقت البناء للتأكد من أن Playwright وجسر واتساب (Baileys v7) يعملان على amd64 و arm64
RUN python - <<'EOF'
import asyncio
from playwright.async_api import async_playwright

async def _check() -> None:
    p = await async_playwright().start()
    await p.stop()

asyncio.run(_check())
print("Playwright driver self-test OK")
EOF

RUN node /app/bridge/whatsapp/server.mjs --self-test

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--loop", "asyncio"]
