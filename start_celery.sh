#!/bin/bash

# Start Celery Worker and Beat for Trading Assistant

echo "Starting Celery Worker and Beat..."
echo "=================================="

# Start Celery Worker in the background
celery -A workers.celery_app worker --loglevel=info &
WORKER_PID=$!
echo "Celery Worker started (PID: $WORKER_PID)"

# Wait a moment for worker to initialize
sleep 2

# Start Celery Beat (scheduler)
celery -A workers.celery_app beat -S sqlalchemy_celery_beat.schedulers:DatabaseScheduler --loglevel=info &
BEAT_PID=$!
echo "Celery Beat started (PID: $BEAT_PID)"

echo "=================================="
echo "Celery services are running!"
echo "Worker PID: $WORKER_PID"
echo "Beat PID: $BEAT_PID"
echo ""
echo "Trade action will execute every 5 minutes"
echo "Press Ctrl+C to stop"
echo "=================================="

# Wait for both processes
wait
