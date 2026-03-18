FROM python:3.11-slim

WORKDIR /app

# Copy requirements
RUN pip install --no-cache-dir torch==2.0.1 --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Expose port 2000
EXPOSE 2000

# Run the MCP server
CMD ["python", "main.py"]
