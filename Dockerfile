# Stage 1: build the React app. Multi-stage: Node stays out of the final image.
FROM node:22-alpine AS frontend
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python API that also serves the built frontend from ./static.
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/ ./
COPY --from=frontend /web/dist ./static
ENV PATH="/app/.venv/bin:$PATH" ENVIRONMENT=production
# Migrate, ensure the account exists, then serve; $PORT is injected by the host.
CMD ["sh", "-c", "alembic upgrade head && python -m app.db.bootstrap && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips=*"]
