FROM python:3.12-slim

WORKDIR /app

# Prevents hard-link warnings when using Docker cache mounts across filesystems
ENV UV_LINK_MODE=copy \
    PYTHONPATH=/app/apps/ai

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY apps/ai/pyproject.toml /app/apps/ai/pyproject.toml
# 1. Install CPU-only PyTorch first (skips ~4 GB of nvidia-cuda-* & triton)
# 2. Remove --no-cache and mount /root/.cache/uv so adding a package only downloads that package
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install --system --torch-backend=cpu torch && \
    uv pip install --system -r /app/apps/ai/pyproject.toml

COPY apps/ai/app /app/apps/ai/app
COPY config /app/config

ENV PYTHONPATH=/app/apps/ai

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
