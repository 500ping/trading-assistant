# Use Python 3.12 slim image as base
FROM python:3.12-slim

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_SYSTEM_PYTHON=1 \
    PATH="/root/.local/bin:$PATH"

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    curl \
    default-mysql-client \
    redis-tools \
    && rm -rf /var/lib/apt/lists/*

# Install UV
RUN curl -LsSf https://astral.sh/uv/install.sh | sh

# Copy dependency files
COPY pyproject.toml ./

# Install Python dependencies using UV
RUN uv pip install --system -r pyproject.toml

# Copy application code
COPY . .

# Make scripts executable
RUN chmod +x run.sh run_worker.sh run_beat.sh

# Create directories for logs and models
RUN mkdir -p /app/logs /app/models

# Expose port for Flask app
EXPOSE 5555

# Default command (can be overridden in docker-compose)
CMD ["./run.sh"]
