# Production Dockerfile for AI Humanoid Robot V2 Backend (Render Web Service)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install FFmpeg and PostgreSQL client runtime libraries
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./alembic.ini

# Create ephemeral audio working directory (Render filesystem is ephemeral)
RUN mkdir -p /app/tmp_audio

EXPOSE 8000

# Run Alembic migrations (idempotent) then launch Uvicorn with WebSocket support
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --ws websockets"]
