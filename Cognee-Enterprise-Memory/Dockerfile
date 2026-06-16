# Multi-stage build for Cognee Enterprise Memory
FROM python:3.12-slim as builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and pre-install dependencies
COPY Cognee-Enterprise-Memory/requirements.txt ./requirements.txt
# COPY event-library /tmp/event-library
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    # pip install --no-cache-dir /tmp/event-library && \
    pip install --no-cache-dir "GitPython>=3.1,<4.0" && \
    python -c "import git; print('GitPython available:', git.__version__)"


# Final stage
FROM python:3.12-slim

WORKDIR /app

# Install only runtime dependencies (no build tools)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy pre-built Python runtime deps from builder
COPY --from=builder /usr/local /usr/local

# Copy application code
COPY Cognee-Enterprise-Memory/ /app/
COPY src/reinvention_ai_auth_shim /app/src/reinvention_ai_auth_shim
#COPY src/reinvention_ai_enterprise_memory /app/src/reinvention_ai_enterprise_memory

# Create non-root user for security
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Environment defaults (override in ECS task definition)
ENV PYTHONUNBUFFERED=1
ENV EM_HOST=0.0.0.0
ENV EM_PORT=8095
ENV EM_LOG_LEVEL=INFO
ENV EM_MEMORY_BACKEND=cognee

# Expose port
EXPOSE 8095

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8095/health || exit 1

# Run the application
CMD ["python", "start_server.py"]
