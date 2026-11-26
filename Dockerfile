FROM ghcr.io/astral-sh/uv:0.11.9 AS uv
FROM python:3.12.13-slim-bookworm
WORKDIR /app
COPY --from=uv /uv /bin/uv
ENV PATH="/app/.venv/bin:${PATH}" PYTHONPATH=/app/backend:/app PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev
COPY backend ./backend
COPY alembic.ini ./
COPY evals/fixtures ./evals/fixtures
COPY evals/live_supply/source-approvals.json ./evals/live_supply/
RUN mkdir -p /app/.state && chown -R 10001:10001 /app/.state
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "campusmatch.api.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
