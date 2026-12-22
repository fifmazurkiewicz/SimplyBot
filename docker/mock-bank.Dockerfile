FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY services/bot-core/pyproject.toml services/bot-core/
COPY services/mock-bank/pyproject.toml services/mock-bank/
COPY voice/gateway/pyproject.toml voice/gateway/
COPY eval/simulator/pyproject.toml eval/simulator/
COPY libs/logbuffer libs/logbuffer
RUN uv sync --frozen --no-dev --package mock-bank

COPY services/mock-bank services/mock-bank

ENV PYTHONUNBUFFERED=1
EXPOSE 8001
CMD [
  "uv", "run", "--package", "mock-bank",
  "uvicorn", "mock_bank.main:app",
  "--host", "0.0.0.0", "--port", "8001"
]