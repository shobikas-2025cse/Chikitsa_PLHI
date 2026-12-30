FROM python:3.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HOME=/home/chikitsa PADDLE_PDX_CACHE_HOME=/home/chikitsa/.paddlex
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 chikitsa \
    && install -d -o chikitsa -g chikitsa "$PADDLE_PDX_CACHE_HOME"
COPY requirements.txt backend/
RUN --mount=type=cache,target=/root/.cache/pip python -m pip install -r backend/requirements.txt
COPY . backend/
ENV PYTEST_ADDOPTS="-o cache_dir=/tmp/pytest-cache"
USER chikitsa
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
