#!/bin/bash
set -e

echo "========================================"
echo "Trading Assistant - Starting Application"
echo "========================================"

# Run database migrations
echo "Running database migrations..."
alembic upgrade head
echo "✓ Migrations completed!"

# Start the application
echo "========================================"
echo "Starting Flask application on port ${APP_PORT:-5555}..."
echo "========================================"
exec python main.py
