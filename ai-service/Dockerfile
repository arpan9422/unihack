# PRISM AI Service — Production Dockerfile
#
# Build:
#   docker build -t prism-ai-service .
#
# Run:
#   docker run --env-file .env -p 8000:8000 prism-ai-service
#
# The .env file must contain all required environment variables.
# See .env.example for the full list.
FROM python:3.12-slim AS base

# Prevent Python from writing .pyc files and enable unbuffered stdout/stderr
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Install system dependencies required by paddleocr/paddleocr and boto3
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    libgl1-mesa-glx \
    wget \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies first (layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ app/

# Create non-root user for security
RUN groupadd -r aiservice && useradd -r -g aiservice aiservice
USER aiservice

# Expose the FastAPI port
EXPOSE 8000

# Health check — lightweight liveness probe
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# Start the application
# Use --host 0.0.0.0 to accept connections from outside the container
# Use --port 8000 as the internal port
# Workers: 1 worker for the background job queue (single-process model)
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
