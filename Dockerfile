# syntax=docker/dockerfile:1.6

# ============================================================
# Stage 1 — builder: compile wheels / install deps
# ============================================================
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Build essentials for psycopg2 / cryptography
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.docker.txt .
RUN pip install --prefix=/install -r requirements.docker.txt


# ============================================================
# Stage 2 — runtime: slim image, non-root, healthcheck
# ============================================================
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/install/bin:$PATH" \
    PYTHONPATH="/install/lib/python3.12/site-packages"

# Runtime libs only
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq5 \
        curl \
        postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Non-root user
RUN groupadd -r catena && useradd -r -g catena -d /app -s /sbin/nologin catena

WORKDIR /app

# Copy installed python packages from builder
COPY --from=builder /install /install

# Copy app source
COPY --chown=catena:catena . .

# Drop privileges
USER catena

EXPOSE 8000

# Healthcheck hits the app's own health endpoint
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://localhost:8000/api/health || exit 1

# Entrypoint runs migrations, then starts gunicorn
COPY --chown=catena:catena scripts/docker-entrypoint.sh /app/docker-entrypoint.sh
RUN chmod +x /app/docker-entrypoint.sh

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["gunicorn", "-k", "uvicorn.workers.UvicornWorker", \
     "-w", "4", "-b", "0.0.0.0:8000", "--access-logfile", "-", \
     "app.main:app"]