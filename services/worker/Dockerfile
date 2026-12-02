FROM python:3.11-slim

WORKDIR /app
RUN pip install --no-cache-dir uv

COPY services/worker/pyproject.toml /app/services/worker/pyproject.toml
RUN uv sync --directory /app/services/worker --no-dev

COPY packages /app/packages
COPY database /app/database
COPY integrations /app/integrations
COPY services/api /app/services/api
COPY services/worker /app/services/worker

WORKDIR /app/services/worker
CMD ["uv", "run", "celery", "-A", "worker.celery_app", "worker", "--loglevel=info"]
