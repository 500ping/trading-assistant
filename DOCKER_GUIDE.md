# Docker Deployment Guide

## Services

The application runs with 5 Docker containers:

1. **MySQL** - Database for trades and signals
2. **Redis** - Message broker for Celery
3. **App** - Flask API server (port 5555)
4. **Celery Worker** - Background task processor
5. **Celery Beat** - Scheduled task scheduler (runs trades every 5 min)

## Quick Start

### 1. Prerequisites

- Docker & Docker Compose installed
- Model files in `models/` directory:
  - `lstm_model.keras`
  - `lstm_model_optimized.keras`
  - `scaler.pkl`

### 2. Configuration

Ensure your `.env` file has all required variables:

```bash
# OKX API Credentials (REQUIRED)
OKX_API_KEY=your_api_key
OKX_API_SECRET=your_api_secret
OKX_PASSPHRASE=your_passphrase
OKX_TESTNET=true

# Database (auto-configured in docker-compose)
MYSQL_ROOT_PASSWORD=root_password
MYSQL_DATABASE=trading_assistant
MYSQL_USER=trading_user
MYSQL_PASSWORD=trading_password

# Redis (auto-configured in docker-compose)
REDIS_PASSWORD=ETaRuujVKHwbEAiJ

# App Settings
DEBUG=false
APP_PORT=5555
```

### 3. Build & Run

```bash
# Build images
docker-compose build

# Start all services
docker-compose up -d

# View logs
docker-compose logs -f

# View specific service logs
docker-compose logs -f app
docker-compose logs -f celery-worker
docker-compose logs -f celery-beat
```

### 4. Initialize Database

```bash
# Run migrations
docker-compose exec app alembic upgrade head
```

### 5. Test API

```bash
# Health check
curl http://localhost:5555/health

# Test trading endpoint
curl -X POST http://localhost:5555/test-trade

# Swagger docs
open http://localhost:5555/docs
```

## Management Commands

### Start/Stop Services

```bash
# Start all
docker-compose up -d

# Stop all
docker-compose down

# Restart specific service
docker-compose restart app
docker-compose restart celery-worker
docker-compose restart celery-beat
```

### View Logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f app
docker-compose logs -f celery-worker
docker-compose logs -f celery-beat

# Last 100 lines
docker-compose logs --tail=100 app
```

### Execute Commands in Containers

```bash
# Python shell
docker-compose exec app python

# Database migrations
docker-compose exec app alembic upgrade head
docker-compose exec app alembic downgrade -1

# MySQL shell
docker-compose exec mysql mysql -u trading_user -p trading_assistant

# Redis CLI
docker-compose exec redis redis-cli -a ETaRuujVKHwbEAiJ
```

### Scale Celery Workers

```bash
# Scale to 3 workers
docker-compose up -d --scale celery-worker=3
```

## Database Access

### MySQL

```bash
# Connect to MySQL
docker-compose exec mysql mysql -u trading_user -p trading_assistant

# View trading signals
SELECT * FROM trading_signals ORDER BY created_at DESC LIMIT 10;

# View trades
SELECT * FROM trades ORDER BY created_at DESC LIMIT 10;

# View trade logs
SELECT * FROM trade_logs ORDER BY created_at DESC LIMIT 10;
```

### Redis

```bash
# Connect to Redis
docker-compose exec redis redis-cli -a ETaRuujVKHwbEAiJ

# View Celery tasks
KEYS celery-task*

# View Celery Beat schedule
KEYS celery-schedule*
```

## Troubleshooting

### Container won't start

```bash
# Check container status
docker-compose ps

# View detailed logs
docker-compose logs <service-name>

# Rebuild and restart
docker-compose down
docker-compose build --no-cache
docker-compose up -d
```

### Database connection issues

```bash
# Check MySQL health
docker-compose exec mysql mysqladmin ping -h localhost -u root -p

# Reset database
docker-compose down -v  # WARNING: Deletes data!
docker-compose up -d
docker-compose exec app alembic upgrade head
```

### Celery tasks not running

```bash
# Check worker status
docker-compose logs celery-worker

# Check beat status
docker-compose logs celery-beat

# Restart workers
docker-compose restart celery-worker celery-beat
```

### Model files missing

```bash
# Check if models exist in container
docker-compose exec app ls -la models/

# Copy models to container (if needed)
docker cp models/. trading-assistant-app:/app/models/
docker-compose restart app celery-worker
```

## Production Deployment

### 1. Update Configuration

```bash
# .env
DEBUG=false
OKX_TESTNET=false  # Use real trading!

# Use strong passwords
MYSQL_ROOT_PASSWORD=<strong-password>
MYSQL_PASSWORD=<strong-password>
REDIS_PASSWORD=<strong-password>
```

### 2. Security Hardening

- Use Docker secrets for sensitive data
- Enable SSL/TLS for MySQL and Redis
- Set up firewall rules
- Use reverse proxy (nginx) for API
- Enable rate limiting

### 3. Monitoring

```bash
# Install monitoring tools
docker-compose exec app pip install prometheus-client

# Add health checks
curl http://localhost:5555/health
```

### 4. Backups

```bash
# Backup MySQL
docker-compose exec mysql mysqldump -u root -p trading_assistant > backup.sql

# Backup volumes
docker run --rm -v trading-assistant_mysql_data:/data -v $(pwd):/backup alpine tar czf /backup/mysql_backup.tar.gz /data
```

## Cleanup

```bash
# Stop and remove containers
docker-compose down

# Remove containers and volumes (WARNING: Deletes data!)
docker-compose down -v

# Remove images
docker-compose down --rmi all

# Clean up everything
docker system prune -a --volumes
```

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Docker Network                          │
│                                                             │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  │
│  │  MySQL   │  │  Redis   │  │   App    │  │  Celery  │  │
│  │  :3306   │  │  :6379   │  │  :5555   │  │  Worker  │  │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘  │
│                                    │              │         │
│                              ┌──────────┐         │         │
│                              │  Celery  │─────────┘         │
│                              │   Beat   │                   │
│                              └──────────┘                   │
└─────────────────────────────────────────────────────────────┘
         │              │              │
         │              │              │
    Persistent     Persistent      External
     Volume         Volume           API
   (mysql_data)   (redis_data)      (OKX)
```

## Environment Variables Reference

| Variable | Description | Default |
|----------|-------------|---------|
| DEBUG | Enable debug mode | false |
| APP_PORT | Flask API port | 5555 |
| MYSQL_HOST | MySQL hostname | mysql |
| MYSQL_PORT | MySQL port | 3306 |
| MYSQL_DATABASE | Database name | trading_assistant |
| MYSQL_USER | MySQL user | trading_user |
| MYSQL_PASSWORD | MySQL password | trading_password |
| REDIS_HOST | Redis hostname | redis |
| REDIS_PORT | Redis port | 6379 |
| REDIS_PASSWORD | Redis password | ETaRuujVKHwbEAiJ |
| OKX_API_KEY | OKX API key | - |
| OKX_API_SECRET | OKX API secret | - |
| OKX_PASSPHRASE | OKX passphrase | - |
| OKX_TESTNET | Use OKX testnet | true |
