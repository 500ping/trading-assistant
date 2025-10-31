#!/bin/bash
set -e

echo "========================================"
echo "Trading Assistant - Starting Celery Worker"
echo "========================================"
exec celery -A workers.celery_app worker --loglevel=info --concurrency=2
