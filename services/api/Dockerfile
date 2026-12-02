FROM python:3.11-slim

WORKDIR /app
RUN pip install --no-cache-dir uv

COPY services/api/pyproject.toml /app/services/api/pyproject.toml
RUN uv sync --directory /app/services/api --no-dev

COPY packages /app/packages
COPY database /app/database
COPY integrations /app/integrations
COPY services/api /app/services/api

WORKDIR /app/services/api
EXPOSE 8000
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
