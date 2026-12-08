# Production container for Chikitsa FastAPI Backend (Google Cloud Run asia-south1)
FROM python:3.13.7-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080

WORKDIR /app

# Create unprivileged runtime user
RUN groupadd --system appgroup && useradd --system --gid appgroup --home /app appuser

COPY requirements.txt ./requirements.txt
RUN pip install --upgrade pip==25.0.1 && pip install -r requirements.txt

COPY . ./backend

RUN chown -R appuser:appgroup /app
USER appuser

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8080\")}/health', timeout=3)" || exit 1

CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 2 --proxy-headers --forwarded-allow-ips='*' --no-access-log"]
