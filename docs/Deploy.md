# Deployment Guide

This guide covers deploying the LLM Agent Template to various environments, including local development, staging, and production.

## Table of Contents

1. [Overview](#overview)
2. [Docker Compose Profiles](#docker-compose-profiles)
3. [Environment Matrix](#environment-matrix)
4. [Local Development Deployment](#local-development-deployment)
5. [Production Deployment](#production-deployment)
6. [Container Configuration](#container-configuration)
7. [Database Management](#database-management)
8. [Monitoring and Health Checks](#monitoring-and-health-checks)
9. [Backup and Restore](#backup-and-restore)
10. [Rollback Procedures](#rollback-procedures)
11. [Troubleshooting](#troubleshooting)

---

## Overview

The LLM Agent Template uses Docker containers for consistent deployment across environments. The architecture consists of:

- **Backend**: FastAPI application (Python 3.11)
- **Frontend**: React + TypeScript application (Node 20)
- **Database**: PostgreSQL with pgvector extension
- **Vector Database**: Separate PostgreSQL instance for embeddings

All services are orchestrated using Docker Compose with environment-specific configurations.

---

## Docker Compose Profiles

### Development Profile

**File**: `infra/compose/docker-compose.dev.yml`

**Purpose**: Local development with hot reload and volume mounts

**Features**:
- Hot reload for backend (uvicorn --reload)
- Hot reload for frontend (vite dev server)
- Source code mounted as volumes
- Exposed ports for direct access
- Development dependencies included
- Debug logging enabled

**Services**:
- Backend: Port 8001 (uvicorn with --reload)
- Frontend: Port 5173 (Vite dev server)
- Database: Port 5432
- Vector DB: Port 6432

**Usage**:
```bash
make dev
# or
docker compose -f infra/compose/docker-compose.dev.yml up
```

### Production Profile

**File**: `infra/compose/docker-compose.prod.yml` (to be created)

**Purpose**: Optimized production deployment

**Features**:
- Multi-stage builds for smaller images
- No volume mounts (code baked into images)
- Production web server (gunicorn for backend)
- Static asset serving (nginx for frontend)
- Health checks configured
- Resource limits enforced
- Security hardening applied

**Services**:
- Backend: Gunicorn with multiple workers
- Frontend: Built static files served by nginx
- Database: Production-optimized PostgreSQL
- Vector DB: Separate instance with tuned config

**Usage**:
```bash
docker compose -f infra/compose/docker-compose.prod.yml up -d
```

---

## Environment Matrix

### Local Development

**Purpose**: Developer machines, quick iteration

| Component | Configuration |
|-----------|--------------|
| Environment | `ENVIRONMENT=development` |
| Backend | Hot reload enabled, debug logs |
| Frontend | Vite dev server with HMR |
| Database | Local Docker container |
| Secrets | `.env` file (not committed) |
| LLM Provider | Optional (mock mode available) |
| Observability | Optional LangSmith |

**Setup**:
```bash
cp .env.example .env
# Edit .env with your API keys (optional for dev)
make dev
```

### Staging

**Purpose**: Pre-production testing, integration tests

| Component | Configuration |
|-----------|--------------|
| Environment | `ENVIRONMENT=staging` |
| Backend | Production build, staging DB |
| Frontend | Production build, staging API |
| Database | Cloud-hosted or dedicated staging DB |
| Secrets | Environment variables or secret manager |
| LLM Provider | Real API keys (rate-limited) |
| Observability | LangSmith enabled |

**Setup**:
```bash
# Use cloud provider's environment variables
# Or use Docker secrets
docker compose -f infra/compose/docker-compose.staging.yml up -d
```

### Production

**Purpose**: Live application serving users

| Component | Configuration |
|-----------|--------------|
| Environment | `ENVIRONMENT=production` |
| Backend | Optimized build, production DB |
| Frontend | Optimized build with CDN |
| Database | High-availability PostgreSQL cluster |
| Secrets | Secret manager (AWS Secrets Manager, etc.) |
| LLM Provider | Production API keys |
| Observability | LangSmith with sampling |

**Required Environment Variables**:
- `OPENAI_API_KEY` - Must be set
- `DATABASE_URL` - Production database connection
- `LANGSMITH_API_KEY` - For observability
- All security features enabled (see Security.md)

---

## Local Development Deployment

### Quick Start

```bash
# 1. Clone and setup
git clone <repository-url>
cd jobcopilot
make setup

# 2. Configure environment
cp .env.example .env
# Edit .env with your API keys (optional)

# 3. Start services
make dev

# 4. Verify deployment
curl http://localhost:8001/status
# Open http://localhost:5173 in browser
```

### Manual Docker Compose

```bash
# Start all services
docker compose -f infra/compose/docker-compose.dev.yml up -d

# View logs
docker compose -f infra/compose/docker-compose.dev.yml logs -f

# Stop services
docker compose -f infra/compose/docker-compose.dev.yml down

# Stop and remove volumes
docker compose -f infra/compose/docker-compose.dev.yml down -v
```

### Accessing Services

| Service | URL | Purpose |
|---------|-----|---------|
| Frontend | http://localhost:5173 | Chat UI |
| Backend API | http://localhost:8001 | API endpoints |
| API Docs | http://localhost:8001/docs | OpenAPI/Swagger UI |
| Database | localhost:5432 | PostgreSQL main DB |
| Vector DB | localhost:6432 | PostgreSQL vector DB |

---

## Production Deployment

### Prerequisites

- Docker and Docker Compose installed
- Domain name configured (optional but recommended)
- SSL certificates (Let's Encrypt recommended)
- Secrets manager configured (AWS, GCP, Azure, or HashiCorp Vault)
- Production database provisioned
- Backup solution in place

### Deployment Steps

#### 1. Build Production Images

```bash
# Build backend
docker build -f infra/docker/backend.Dockerfile -t llm-agent-backend:latest .

# Build frontend
docker build -f infra/docker/frontend.Dockerfile -t llm-agent-frontend:latest .

# Tag for registry (example: AWS ECR)
docker tag llm-agent-backend:latest <registry>/llm-agent-backend:v0.1.0
docker tag llm-agent-frontend:latest <registry>/llm-agent-frontend:v0.1.0

# Push to registry
docker push <registry>/llm-agent-backend:v0.1.0
docker push <registry>/llm-agent-frontend:v0.1.0
```

#### 2. Configure Production Environment

Create production environment variables:

```bash
# Required
export ENVIRONMENT=production
export OPENAI_API_KEY=<your-key>
export DATABASE_URL=postgresql://user:pass@host:5432/dbname
export VECTOR_DATABASE_URL=postgresql://user:pass@host:5432/vectordb
export LANGSMITH_API_KEY=<your-key>

# Security (required in production)
export SECURITY_PII_REDACTION_ENABLED=true
export SECURITY_INPUT_MODERATION_ENABLED=true
export RATE_LIMIT_ENABLED=true

# Optional optimizations
export LLM_MAX_RETRIES=3
export LLM_TIMEOUT=30
export CORS_ORIGINS=https://yourdomain.com
```

#### 3. Run Database Migrations

```bash
# Connect to production database
# Run migrations before deploying new code
make migrate

# Or manually:
docker run --rm \
  -e DATABASE_URL=$DATABASE_URL \
  llm-agent-backend:latest \
  alembic upgrade head
```

#### 4. Deploy Services

**Option A: Docker Compose (Single Server)**

```bash
# Create docker-compose.prod.yml with production config
docker compose -f infra/compose/docker-compose.prod.yml up -d

# Verify deployment
docker compose -f infra/compose/docker-compose.prod.yml ps
docker compose -f infra/compose/docker-compose.prod.yml logs
```

**Option B: Kubernetes (Multi-Server)**

```bash
# Apply Kubernetes manifests (to be created)
kubectl apply -f k8s/namespace.yml
kubectl apply -f k8s/secrets.yml
kubectl apply -f k8s/backend-deployment.yml
kubectl apply -f k8s/frontend-deployment.yml
kubectl apply -f k8s/ingress.yml
```

**Option C: Cloud Platforms**

##### AWS Deployment (ECS/Fargate)

```bash
# Use AWS CLI or Terraform
aws ecs create-cluster --cluster-name llm-agent-prod
aws ecs create-service --cluster llm-agent-prod \
  --service-name backend \
  --task-definition llm-agent-backend:1

# Use RDS for database
# Use ALB for load balancing
# Use CloudFront for frontend CDN
```

##### Google Cloud Deployment (Cloud Run)

```bash
# Deploy backend
gcloud run deploy llm-agent-backend \
  --image gcr.io/<project>/llm-agent-backend:v0.1.0 \
  --platform managed \
  --region us-central1 \
  --set-env-vars ENVIRONMENT=production

# Deploy frontend
gcloud run deploy llm-agent-frontend \
  --image gcr.io/<project>/llm-agent-frontend:v0.1.0 \
  --platform managed \
  --region us-central1

# Use Cloud SQL for database
```

#### 5. Post-Deployment Verification

```bash
# Health check
curl https://api.yourdomain.com/status

# Test chat endpoint
curl -X POST https://api.yourdomain.com/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello", "session_id": "test-123"}'

# Check logs
docker compose -f infra/compose/docker-compose.prod.yml logs backend

# Verify LangSmith traces
# Check LangSmith dashboard for incoming traces
```

---

## Container Configuration

### Resource Limits

**Development** (docker-compose.dev.yml):
```yaml
services:
  backend:
    deploy:
      resources:
        limits:
          cpus: '1.0'
          memory: 1G
        reservations:
          cpus: '0.5'
          memory: 512M
```

**Production** (recommended):
```yaml
services:
  backend:
    deploy:
      resources:
        limits:
          cpus: '2.0'
          memory: 2G
        reservations:
          cpus: '1.0'
          memory: 1G
      restart_policy:
        condition: on-failure
        delay: 5s
        max_attempts: 3
```

### Health Checks

**Backend Health Check**:
```yaml
services:
  backend:
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/status"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 40s
```

**Database Health Check**:
```yaml
services:
  db:
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 10s
      timeout: 5s
      retries: 5
```

### Logging Configuration

**Development**: JSON logs to stdout

**Production**: Structured logging with log driver

```yaml
services:
  backend:
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
        labels: "service,environment"
```

For cloud deployments, use platform-specific logging (CloudWatch, Stackdriver, etc.).

---

## Database Management

### Connection Configuration

**Development**:
```bash
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/agent
VECTOR_DATABASE_URL=postgresql://postgres:postgres@localhost:6432/vector
```

**Production**:
```bash
# Use connection pooling
DATABASE_URL=postgresql://user:pass@prod-db.example.com:5432/agent?pool_size=20&max_overflow=10

# Enable SSL
DATABASE_URL=postgresql://user:pass@prod-db.example.com:5432/agent?sslmode=require
```

### Running Migrations

**Locally**:
```bash
make migrate

# Or manually:
source .venv/bin/activate
cd backend
alembic upgrade head
```

**Production** (from Docker):
```bash
docker run --rm \
  -e DATABASE_URL=$DATABASE_URL \
  llm-agent-backend:latest \
  alembic upgrade head
```

**Create New Migration**:
```bash
# After modifying SQLAlchemy models
cd backend
alembic revision --autogenerate -m "Description of changes"
alembic upgrade head
```

### Database Initialization

**First-time setup**:
```bash
# 1. Create databases
createdb agent
createdb vector

# 2. Enable pgvector extension
psql -d agent -c "CREATE EXTENSION IF NOT EXISTS vector;"
psql -d vector -c "CREATE EXTENSION IF NOT EXISTS vector;"

# 3. Run migrations
make migrate

# 4. Seed data (optional)
python backend/scripts/seed_data.py
```

---

## Monitoring and Health Checks

### Endpoint Health Checks

**Status Endpoint**: `GET /status`

Returns:
```json
{
  "status": "healthy",
  "version": "0.1.0",
  "environment": "production",
  "database": "connected",
  "llm_provider": "openai"
}
```

**Readiness Check**: Verify all dependencies are ready

```bash
#!/bin/bash
# healthcheck.sh

# Check API responds
if ! curl -f http://localhost:8000/status; then
  exit 1
fi

# Check database connection
if ! pg_isready -h localhost -p 5432; then
  exit 1
fi

exit 0
```

### Monitoring Metrics

**Key Metrics to Monitor**:

1. **API Latency**
   - p50, p95, p99 response times
   - Target: p95 < 3.5s (non-RAG), < 6s (RAG)

2. **Error Rates**
   - 4xx errors (client errors)
   - 5xx errors (server errors)
   - Target: < 1% error rate

3. **Resource Usage**
   - CPU utilization (target: < 70% average)
   - Memory usage (watch for leaks)
   - Database connections (check pool saturation)

4. **LLM Provider**
   - Token usage (track costs)
   - Rate limit errors
   - Provider latency

5. **Database**
   - Connection pool usage
   - Query performance
   - Storage usage

**Monitoring Tools**:
- LangSmith for LLM traces and costs
- Prometheus + Grafana for system metrics
- Cloud provider monitoring (CloudWatch, Stackdriver)
- Database monitoring (pgAdmin, Datadog)

### Alerting

**Critical Alerts** (immediate action):
- API down (health check failures)
- Database unreachable
- High error rate (> 5%)
- Out of memory
- LLM provider authentication failures

**Warning Alerts** (investigate soon):
- High latency (p95 > threshold)
- Elevated error rate (1-5%)
- High resource usage (> 80%)
- LLM provider rate limits
- Database slow queries

---

## Backup and Restore

### Database Backups

#### Automated Backups (Recommended)

**Using pg_dump (cron job)**:

```bash
#!/bin/bash
# backup-db.sh

BACKUP_DIR="/backups/llm-agent"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
DB_NAME="agent"

# Create backup
pg_dump -h localhost -U postgres -d $DB_NAME \
  -F c -b -v \
  -f "$BACKUP_DIR/agent_$TIMESTAMP.dump"

# Keep only last 30 days of backups
find $BACKUP_DIR -name "agent_*.dump" -mtime +30 -delete

# Upload to S3 (optional)
aws s3 cp "$BACKUP_DIR/agent_$TIMESTAMP.dump" \
  s3://your-backup-bucket/llm-agent/
```

**Cron schedule** (daily at 2 AM):
```bash
0 2 * * * /path/to/backup-db.sh
```

**Cloud Provider Backups**:
- AWS RDS: Automated snapshots (retention 7-35 days)
- Google Cloud SQL: Automated backups (retention 7-365 days)
- Azure Database: Automated backups (retention 7-35 days)

#### Manual Backup

```bash
# Full database backup
pg_dump -h localhost -U postgres -d agent \
  -F c -b -v -f agent_backup.dump

# Vector database backup
pg_dump -h localhost -U postgres -d vector \
  -F c -b -v -f vector_backup.dump

# Backup both databases
make backup  # (implement in Makefile)
```

### Restore Procedures

#### Full Database Restore

```bash
# Stop application first
make down

# Drop and recreate database
dropdb agent
createdb agent

# Restore from backup
pg_restore -h localhost -U postgres -d agent \
  -v agent_backup.dump

# Run migrations to ensure schema is current
make migrate

# Restart application
make dev  # or make up for production
```

#### Point-in-Time Recovery (Cloud)

**AWS RDS**:
```bash
# Restore to specific timestamp
aws rds restore-db-instance-to-point-in-time \
  --source-db-instance-identifier prod-db \
  --target-db-instance-identifier prod-db-restored \
  --restore-time 2025-10-12T14:00:00Z
```

**Google Cloud SQL**:
```bash
gcloud sql backups restore BACKUP_ID \
  --backup-instance=INSTANCE_NAME \
  --restore-instance=NEW_INSTANCE_NAME
```

#### Disaster Recovery Plan

1. **RTO (Recovery Time Objective)**: 4 hours
2. **RPO (Recovery Point Objective)**: 1 hour

**Steps**:
1. Identify issue and trigger DR plan
2. Restore latest backup (automated or manual)
3. Run database migrations
4. Deploy application from last known good version
5. Verify all services healthy
6. Update DNS/load balancers if needed
7. Communicate status to stakeholders
8. Conduct post-mortem

---

## Rollback Procedures

### Application Rollback

#### Docker Compose Deployment

```bash
# 1. Identify last good version
docker images | grep llm-agent

# 2. Stop current deployment
docker compose -f infra/compose/docker-compose.prod.yml down

# 3. Update image tags to previous version
# Edit docker-compose.prod.yml or use environment variables
export BACKEND_VERSION=v0.0.9
export FRONTEND_VERSION=v0.0.9

# 4. Deploy previous version
docker compose -f infra/compose/docker-compose.prod.yml up -d

# 5. Verify rollback
curl http://localhost:8001/status
```

#### Container Registry Rollback

```bash
# Pull previous image
docker pull <registry>/llm-agent-backend:v0.0.9

# Tag as latest
docker tag <registry>/llm-agent-backend:v0.0.9 \
  <registry>/llm-agent-backend:latest

# Restart services
docker compose restart backend
```

### Database Rollback

**Rollback Migration** (one step):
```bash
alembic downgrade -1
```

**Rollback to Specific Version**:
```bash
# Check migration history
alembic history

# Rollback to specific revision
alembic downgrade <revision_id>
```

**Full Database Restore** (last resort):
```bash
# Restore from backup (see Backup section)
pg_restore -h localhost -U postgres -d agent agent_backup.dump

# Downgrade migrations to match backup
alembic downgrade <revision_at_backup_time>
```

### Rollback Verification

```bash
# Check application version
curl http://localhost:8001/status | jq .version

# Check database migration version
docker exec -it backend alembic current

# Check logs for errors
docker compose logs -f --tail=100 backend

# Run smoke tests
make test:integration
```

---

## Troubleshooting

### Common Deployment Issues

#### 1. Container Won't Start

**Symptoms**: Service exits immediately or crashes

**Diagnosis**:
```bash
# Check container logs
docker compose logs backend

# Check container status
docker compose ps

# Inspect container
docker inspect <container_id>
```

**Common Causes**:
- Missing environment variables
- Database connection failure
- Port already in use
- Insufficient resources

**Solutions**:
```bash
# Verify environment variables
docker compose config

# Check port conflicts
lsof -i :8000

# Increase resources in docker-compose.yml
deploy:
  resources:
    limits:
      memory: 2G
```

#### 2. Database Connection Errors

**Symptoms**: `ConnectionRefusedError` or `OperationalError`

**Diagnosis**:
```bash
# Check database is running
docker compose ps db

# Test database connection
docker exec -it db psql -U postgres -d agent -c "SELECT 1"

# Check DATABASE_URL format
echo $DATABASE_URL
```

**Solutions**:
```bash
# Restart database
docker compose restart db

# Wait for database to be ready
docker compose up -d db
sleep 10
docker compose up backend

# Check database logs
docker compose logs db
```

#### 3. Frontend Can't Connect to Backend

**Symptoms**: CORS errors, 404 errors in browser console

**Diagnosis**:
```bash
# Check backend is running
curl http://localhost:8001/status

# Check VITE_API_BASE_URL
docker compose exec frontend env | grep VITE_API_BASE_URL

# Check CORS configuration
curl -H "Origin: http://localhost:5173" \
  -H "Access-Control-Request-Method: POST" \
  -X OPTIONS http://localhost:8001/chat
```

**Solutions**:
```bash
# Update frontend API URL
export VITE_API_BASE_URL=http://localhost:8001

# Update backend CORS settings
export CORS_ORIGINS=http://localhost:5173

# Restart services
docker compose restart backend frontend
```

#### 4. Build Failures

**Symptoms**: Docker build errors

**Common Issues**:
- Outdated base image
- Missing dependencies in requirements.txt or package.json
- Build context too large

**Solutions**:
```bash
# Clear Docker cache
docker builder prune -a

# Rebuild without cache
docker compose build --no-cache

# Check .dockerignore is configured
cat .dockerignore
```

#### 5. Performance Issues

**Symptoms**: Slow responses, high CPU/memory usage

**Diagnosis**:
```bash
# Check resource usage
docker stats

# Check backend logs for slow queries
docker compose logs backend | grep "slow"

# Check LangSmith for LLM latency
```

**Solutions**:
```bash
# Increase container resources
# Add to docker-compose.yml:
deploy:
  resources:
    limits:
      cpus: '2.0'
      memory: 2G

# Enable connection pooling
DATABASE_URL=postgresql://...?pool_size=20

# Enable LLM response caching (if implemented)
```

#### 6. Health Check Failures

**Symptoms**: Container marked as unhealthy

**Diagnosis**:
```bash
# Check health status
docker inspect <container_id> | grep -A 10 Health

# Test health endpoint manually
curl http://localhost:8000/status

# Check health check logs
docker logs <container_id> 2>&1 | grep health
```

**Solutions**:
```bash
# Adjust health check timing
healthcheck:
  interval: 60s  # Increase interval
  timeout: 30s   # Increase timeout
  start_period: 60s  # Allow more startup time

# Verify health endpoint works
docker compose exec backend curl localhost:8000/status
```

### Emergency Procedures

#### Complete System Reset (Development)

```bash
# Stop all services
docker compose down -v

# Remove all images
docker rmi $(docker images -q llm-agent*)

# Clean build artifacts
make clean

# Rebuild from scratch
make setup
make dev
```

#### Data Corruption Recovery

```bash
# 1. Stop application
docker compose down

# 2. Restore from backup
pg_restore -h localhost -U postgres -d agent agent_backup.dump

# 3. Verify data integrity
docker exec -it db psql -U postgres -d agent -c "SELECT COUNT(*) FROM sessions"

# 4. Restart application
docker compose up -d

# 5. Run data integrity checks
make test:integration
```

### Getting Help

- **Documentation**: Review `/docs` directory
- **Logs**: Check Docker logs for error details
- **GitHub Issues**: Report bugs or request features
- **Community**: (Add Discord/Slack link if available)
- **Support**: (Add support email if available)

---

## Next Steps

After successful deployment:

1. **Set up monitoring**: Configure LangSmith, Prometheus, or cloud monitoring
2. **Configure backups**: Set up automated database backups
3. **Set up alerts**: Configure alerts for critical metrics
4. **Review security**: Follow [Security.md](./Security.md) checklist
5. **Load testing**: Test system under expected load
6. **Create runbooks**: Document operational procedures
7. **Train team**: Ensure team knows deployment and rollback procedures

---

## Related Documentation

- [Setup Guide](./Setup.md) - Initial setup and configuration
- [Security Guide](./Security.md) - Security hardening and best practices
- [Observability Guide](./Observability.md) - Monitoring and tracing
- [Memory & RAG Guide](./Memory-RAG.md) - Data management
