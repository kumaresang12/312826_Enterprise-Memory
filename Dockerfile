FROM python:3.13-slim

WORKDIR /app

# Install event-library first
COPY event-library /event-library
RUN pip install --no-cache-dir /event-library

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    tesseract-ocr \
    tesseract-ocr-eng \
    poppler-utils \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# Install Python dependencies with timeout and retries
RUN pip install --no-cache-dir \
    --default-timeout=1000 \
    --retries 5 \
    -r requirements.txt

# Copy application code
COPY src/ ./src/
COPY migrations/ ./migrations/
COPY alembic.ini ./
COPY entrypoint.sh ./
COPY .env* ./

RUN chmod +x /app/entrypoint.sh

# Expose port
EXPOSE 8000

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

# Run Alembic migrations before launching the main container command
ENTRYPOINT ["/app/entrypoint.sh"]

# Default command (can be overridden by docker-compose/k8s)
CMD ["opentelemetry-instrument", "uvicorn", "src.reinvention_ai_enterprise_memory.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]