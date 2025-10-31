#!/bin/bash
set -e

echo "========================================"
echo "Trading Assistant - Starting Celery Beat"
echo "========================================"
exec celery -A workers.celery_app beat --loglevel=info
