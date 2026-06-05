# Cognee Enterprise Memory — ECS Deployment Guide

## Overview

This guide covers deploying **Cognee-Enterprise-Memory** alongside the existing **Cognee-Upstream** service on ECS.

### Architecture

```
┌─────────────────────────────────────────┐
│          ECS Cluster                    │
├─────────────────────────────────────────┤
│                                         │
│  ┌──────────────────────┐               │
│  │ Cognee-Upstream      │               │
│  │ (port 8091)          │               │
│  │ - Existing Service   │               │
│  └──────────────────────┘               │
│           ▲                             │
│           │ HTTP (service discovery)    │
│           │                             │
│  ┌────────▼──────────────┐              │
│  │ Enterprise-Memory     │              │
│  │ (port 8095)           │              │
│  │ - New Service         │              │
│  └───────────────────────┘              │
│                                         │
└─────────────────────────────────────────┘
         │         │
         │         │ Shared DB
         │         ▼
      ALB/NLB   RDS Postgres (cognee_db)
                (schemas: cognee, em)
```

## Changes Required

### 1. Build & Push Docker Image

```bash
# From workspace root
cd Cognee-Enterprise-Memory

# Build image
docker build -t cognee-enterprise-memory:latest .

# Tag for ECR
docker tag cognee-enterprise-memory:latest \
  YOUR_AWS_ACCOUNT_ID.dkr.ecr.YOUR_AWS_REGION.amazonaws.com/cognee-enterprise-memory:latest

# Login to ECR
aws ecr get-login-password --region YOUR_AWS_REGION | docker login --username AWS --password-stdin \
  YOUR_AWS_ACCOUNT_ID.dkr.ecr.YOUR_AWS_REGION.amazonaws.com

# Push to ECR
docker push YOUR_AWS_ACCOUNT_ID.dkr.ecr.YOUR_AWS_REGION.amazonaws.com/cognee-enterprise-memory:latest
```

### 2. AWS Secrets Manager Setup

Store sensitive credentials (not in task definition):

```bash
# DB connection string
aws secretsmanager create-secret \
  --name cognee/em-db-dsn \
  --secret-string 'postgresql://USER:PASSWORD@RDS_ENDPOINT:5432/cognee_db' \
  --region YOUR_AWS_REGION

# Upstream Cognee password
aws secretsmanager create-secret \
  --name cognee/upstream-password \
  --secret-string 'your-upstream-password' \
  --region YOUR_AWS_REGION

# Optional: static token (if not using JWT)
aws secretsmanager create-secret \
  --name cognee/upstream-token \
  --secret-string 'your-static-token' \
  --region YOUR_AWS_REGION
```

### 3. ECS Service Discovery

Ensure both services are in the **same service discovery namespace** so they can communicate:

#### Option A: CloudMap (AWS Service Discovery)

```bash
# Services should be registered as:
# - cognee-upstream:8091
# - enterprise-memory:8095

# In your ECS service definition, use service discovery with namespace
# "cognee-local" or similar
```

#### Option B: ECS Service Links (Simpler)

If both tasks run in the same ECS service/cluster with container links:

```json
"links": ["cognee-upstream:cognee-upstream"]
```

Then `COGNEE_UPSTREAM_URL=http://cognee-upstream:8091` will resolve.

### 4. Database Schema Initialization

The app auto-creates the `em` schema on startup, but verify Postgres is accessible:

```bash
# Test connectivity from ECS task
psql -h RDS_ENDPOINT -U postgres -d cognee_db -c \
  "CREATE SCHEMA IF NOT EXISTS em; SELECT 1;"
```

### 5. Task Definition Configuration

Use the provided [ecs-task-definition.json](ecs-task-definition.json) template and update:

- `YOUR_AWS_ACCOUNT_ID` — your AWS account ID
- `YOUR_AWS_REGION` — e.g., `us-east-1`
- `COGNEE_UPSTREAM_URL` — set to the upstream service's reachable address:
  - ECS Service Discovery: `http://cognee-upstream:8091`
  - ALB endpoint: `http://cognee-upstream-alb.internal:8091`
  - Public endpoint: `http://cognee-upstream.example.com` (if ALB is public)
- Secrets ARNs — update with your actual secret names

### 6. Network Configuration

#### VPC & Security Groups

```
Enterprise-Memory Task
  ↓ (outbound 8091)
  Upstream Cognee Task (security group allows :8091 from EM)
  
Both tasks → RDS Postgres (security group allows :5432 from both)
```

**Security group rules:**
- `em-sg`: allow outbound to `upstream-sg:8091` and `rds-sg:5432`
- `upstream-sg`: allow inbound from `em-sg:8091`
- `rds-sg`: allow inbound from `em-sg:5432` and `upstream-sg:5432`

### 7. ALB / Load Balancing (Optional)

If you want a public/internal endpoint for the UI and API:

```
Client → ALB:80/443
         ↓
    ECS Service (Enterprise-Memory:8095)
    
Register target group pointing to port 8095.
```

### 8. Logging

CloudWatch logs are automatically configured in the task definition:

```
Log Group:  /ecs/cognee-enterprise-memory
Log Stream: ecs/enterprise-memory/{task-id}
```

View logs:

```bash
aws logs tail /ecs/cognee-enterprise-memory --follow
```

### 9. Health Checks & Monitoring

The Dockerfile includes a health check endpoint:

```
GET /health → {"status": "ok", "upstream": "http://cognee-upstream:8091"}
```

Metrics to monitor:

- `EM_DB_POOL_MAX=20` — increase if connections are exhausted
- `EM_RATE_LIMIT_MAX_CONCURRENT=32` — reject requests if saturated
- `EM_ANYIO_THREADS=64` — thread pool for background I/O

### 10. Environment Variables (Priority Order)

The app reads settings in this order:

1. **ECS task definition `environment`** — overrides `.env.docker`
2. **ECS task definition `secrets`** — from Secrets Manager
3. **`.env.docker`** — fallback (if running locally)

### 11. Multi-Worker Scaling

⚠️ **Important**: `EM_UVICORN_WORKERS=1` is the default and **required** unless you:

- Move JWT cache to Redis (shared across workers)
- Move rate-limit state to Redis
- Move tracing buffer to Redis

For now, run **one task per ECS service** or use horizontal scaling (multiple task definitions) instead of worker scaling.

To scale horizontally:

```bash
aws ecs update-service \
  --cluster cognee-cluster \
  --service enterprise-memory \
  --desired-count 2  # or more
```

---

## Deployment Checklist

- [ ] Build Dockerfile and push to ECR
- [ ] Create Secrets Manager entries (DB DSN, upstream password, token)
- [ ] Create CloudWatch log group: `/ecs/cognee-enterprise-memory`
- [ ] Register ECS task definition with correct image URI and secret ARNs
- [ ] Create ECS service with:
  - Service discovery pointing to `cognee-upstream:8091`
  - Correct security groups
  - Network: same VPC as upstream Cognee and RDS
  - Desired count: 1 (or more with horizontal scaling)
- [ ] Test connectivity: `curl http://ENTERPRISE_MEMORY_ENDPOINT/health`
- [ ] Test API: `curl http://ENTERPRISE_MEMORY_ENDPOINT/api/v1/collections`
- [ ] Verify Postgres schema `em` was created: `psql -c "SELECT schema_name FROM information_schema.schemata WHERE schema_name='em';"`

---

## Example: Deploy via CLI

```bash
# 1. Push image (from step 1 above)
docker push YOUR_ACCOUNT.dkr.ecr.YOUR_REGION.amazonaws.com/cognee-enterprise-memory:latest

# 2. Register task definition
aws ecs register-task-definition \
  --cli-input-json file://ecs-task-definition.json \
  --region YOUR_AWS_REGION

# 3. Create or update ECS service
aws ecs create-service \
  --cluster cognee-cluster \
  --service-name enterprise-memory \
  --task-definition cognee-enterprise-memory:1 \
  --desired-count 1 \
  --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={subnets=[subnet-xxx],securityGroups=[sg-xxx],assignPublicIp=DISABLED}" \
  --service-registries "registryArn=arn:aws:servicediscovery:...,containerName=enterprise-memory,containerPort=8095" \
  --region YOUR_AWS_REGION

# 4. Wait for service to stabilize
aws ecs wait services-stable \
  --cluster cognee-cluster \
  --services enterprise-memory \
  --region YOUR_AWS_REGION

# 5. Get the task public/private IP and test
aws ecs list-tasks --cluster cognee-cluster --service-name enterprise-memory \
  | jq -r '.taskArns[0]' | xargs -I {} \
  aws ecs describe-tasks --cluster cognee-cluster --tasks {} \
  | jq '.tasks[0].containerInstances'
```

---

## Troubleshooting

### Container fails to start

```bash
# Check logs
aws logs tail /ecs/cognee-enterprise-memory --follow

# Common issues:
# 1. DB_DSN secret not found → verify ARN in task definition
# 2. Cannot reach upstream Cognee → check security groups + service discovery
# 3. Port 8095 already in use → check if another container is using it
```

### Connection to upstream times out

```bash
# 1. Verify upstream service is running
aws ecs describe-services --cluster cognee-cluster --services cognee-upstream

# 2. Check task security group allows outbound to upstream:8091
# 3. Test from inside container
docker exec CONTAINER_ID curl -v http://cognee-upstream:8091/health
```

### Postgres schema not created

```bash
# Check if DB is reachable and credentials are correct
psql -h RDS_ENDPOINT -U postgres -d cognee_db

# Manually create schema (task definition will do this on startup)
CREATE SCHEMA IF NOT EXISTS em;
```

### Rate limit / concurrency errors

```bash
# Increase in task definition
EM_RATE_LIMIT_MAX_CONCURRENT=64  # default 32
EM_ANYIO_THREADS=128              # default 64
```

---

## Security Best Practices

✅ **Already implemented:**
- Non-root user in Dockerfile (`appuser`)
- Secrets stored in AWS Secrets Manager (not in task definition)
- Health check endpoint available for ECS monitoring

⚠️ **Recommended:**
- Enable ALB access logs to S3
- Restrict upstream/DB security groups to minimum required ports
- Rotate upstream credentials monthly
- Enable ECS Exec for debugging (requires IAM role)
- Use VPC endpoint for Secrets Manager (no NAT needed)
- Enable API Gateway WAF if exposing to public internet

---

## Performance Tuning

| Setting | Default | Tune For |
|---------|---------|----------|
| `EM_DB_POOL_MAX` | 10 | 20–50 for high load |
| `EM_ANYIO_THREADS` | 64 | 128+ for many background tasks |
| `EM_RATE_LIMIT_MAX_CONCURRENT` | 32 | 64–128 for bursty traffic |
| `COGNEE_UPSTREAM_MAX_CONNECTIONS` | 50 | increase if cognify jobs are slow |
| `COGNEE_UPSTREAM_TIMEOUT` | 120s | 180s+ for large graph builds |

Adjust in `ecs-task-definition.json` `environment` section.

---

## Next Steps

1. **Build & test locally**: `docker build -t cognee-em . && docker run -p 8095:8095 --env-file .env.docker cognee-em`
2. **Push to ECR** (steps above)
3. **Deploy ECS service** using the checklist
4. **Monitor** via CloudWatch logs and `/health` endpoint
5. **Scale horizontally** if needed (add more ECS tasks, not more uvicorn workers)
