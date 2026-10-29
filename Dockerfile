# Use official Python 3.12 slim image
FROM python:3.12-slim AS builder

# Prevent Python from writing .pyc files and enable unbuffered logging
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install system dependencies for asyncpg/postgres
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Upgrade pip and install dependencies
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir --upgrade pip setuptools wheel && \
    pip install --no-cache-dir -r requirements.txt -r requirements-dev.txt

# Final Stage
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder
COPY --from=builder /usr/local/lib/python3.12/site-packages/ /usr/local/lib/python3.12/site-packages/
COPY --from=builder /usr/local/bin/ /usr/local/bin/

# Create a non-root user before chown (user must exist first)
RUN addgroup --system appuser && adduser --system --group appuser

# Create app directories owned by the runtime user
RUN mkdir -p /app/logs /app/data/uploads /app/frontend/Storefront/public && chown -R appuser:appuser /app/logs /app/data/uploads

# Backend-only live deploy tree excludes frontend/; bundle R0 hero pack for f2a3 migration.
COPY app/data/seeds/hero_design_r0.json /app/frontend/Storefront/public/hero-design.json

# Copy application code
COPY --chown=appuser:appuser . .

# Ensure the entrypoint is executable
RUN chmod +x /app/docker-entrypoint.sh

# Switch to non-root user
USER appuser

# Expose port
EXPOSE 8000

# Health check (readiness verifies DB/Redis, matching docker-compose)
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/ready || exit 1

# Apply migrations, then run the application.
# Invoked via `sh` so it works even when a bind mount shadows the image's +x bit.
ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
