FROM node:24-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY web .
RUN npm run build

FROM python:3.12-alpine AS build
RUN pip install --no-cache-dir uv==0.12.1
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock README.md LICENSE NOTICE ./
RUN uv sync --locked --no-dev --all-extras --no-install-project
COPY src src
RUN uv sync --locked --no-dev --all-extras --no-editable

FROM python:3.12-alpine
RUN adduser -D -H pevok
WORKDIR /app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
COPY --from=build /app/.venv .venv
COPY alembic.ini LICENSE NOTICE ./
COPY migrations migrations
COPY --from=web /web/dist web/dist
USER pevok
EXPOSE 8700
CMD ["sh", "-c", "alembic upgrade head && exec pevok serve --host 0.0.0.0"]
