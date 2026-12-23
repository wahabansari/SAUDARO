FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev

FROM python:3.12-slim
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build --chown=app:app /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
# Forwarded headers are trusted only from private addresses (Railway's proxy). Never '*': a caller could fake its IP.
ENV FORWARDED_ALLOW_IPS="127.0.0.1,10.0.0.0/8,172.16.0.0/12,fd00::/8"
CMD ["sh", "-c", "uvicorn saudaro_api.main:create_app --factory --host 0.0.0.0 --port ${PORT:-8000} --no-server-header --proxy-headers --forwarded-allow-ips=\"${FORWARDED_ALLOW_IPS}\""]
