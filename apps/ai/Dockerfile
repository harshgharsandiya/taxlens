FROM python:3.12-slim

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY apps/ai/pyproject.toml /app/apps/ai/pyproject.toml
RUN uv pip install --system --no-cache -r /app/apps/ai/pyproject.toml

COPY apps/ai/app /app/apps/ai/app
COPY config /app/config

ENV PYTHONPATH=/app/apps/ai

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
