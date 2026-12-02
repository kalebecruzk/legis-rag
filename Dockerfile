# Imagem única: API + interface Gradio na porta 7860, índice criado no build (sem rede em runtime).
ARG BASE_IMAGE=python:3.12-slim
FROM ${BASE_IMAGE} AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    LEGISRAG_MODEL_CACHE=/app/.cache/models \
    PATH="/app/.venv/bin:$PATH"

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv

RUN useradd --create-home --uid 1000 legisrag
WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY data/raw ./data/raw
RUN uv sync --frozen --no-dev \
    && legisrag ingest \
    && legisrag index \
    && chown -R legisrag:legisrag /app

USER legisrag
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/health')"
CMD ["uvicorn", "legisrag.app:app", "--host", "0.0.0.0", "--port", "7860"]
