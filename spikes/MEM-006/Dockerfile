# Use official Python slim image (good balance between size and functionality)
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies (minimal for pymilvus)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first → better layer caching
COPY requirements.txt .

# Install Python dependencies (includes matplotlib, numpy, pytest, pymilvus)
RUN pip install --no-cache-dir -r requirements.txt

# Copy all application code, tests, visualizations, and deployment scripts
COPY main.py .
COPY visualizations.py .
COPY run_all_tests.py .
COPY test_mem006.py .
COPY memory_acl.rego .
COPY deployment.py .

# Create output directories
RUN mkdir -p charts logs htmlcov

# Create volume mount point for outputs (logs, charts, coverage reports, audit logs)
VOLUME /app

# Health check: verify Milvus and dependencies are working
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import pymilvus, numpy, matplotlib; print('OK')" || exit 1

# Default command: run the complete test suite with visualization generation
CMD ["python", "run_all_tests.py"]