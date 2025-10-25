# Multi-stage Dockerfile for Broadcastify Transcriber
# Stage 1: Builder - Install dependencies
FROM python:3.9-slim as builder

WORKDIR /app

# Install system dependencies required for compilation
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ffmpeg \
    libpq-dev \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip setuptools wheel && \
    pip install --no-cache-dir -r requirements.txt

# Stage 2: Runtime - Minimal image
FROM python:3.9-slim

WORKDIR /app

# Install runtime dependencies only (no build tools)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user for security (optional but recommended)
RUN useradd -m -u 1000 broadcastify && \
    chown -R broadcastify:broadcastify /app

# Copy Python packages from builder
COPY --from=builder /usr/local/lib/python3.9/site-packages /usr/local/lib/python3.9/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application code
COPY --chown=broadcastify:broadcastify . .

# Create directories for logs and models
RUN mkdir -p /app/logs /app/models && \
    chown -R broadcastify:broadcastify /app/logs /app/models

# Switch to non-root user
USER broadcastify

# Set Python to unbuffered mode (real-time logging)
ENV PYTHONUNBUFFERED=1

# Health check (optional)
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import psycopg2; print('OK')" || exit 1

# Entry point
ENTRYPOINT ["python", "scripts/transcribe.py"]
CMD ["--help"]

# Metadata
LABEL maintainer="Broadcastify Transcriber Dev"
LABEL description="Broadcastify Transcriber - Real-time audio transcription and keyword detection"
LABEL version="0.1.0"
