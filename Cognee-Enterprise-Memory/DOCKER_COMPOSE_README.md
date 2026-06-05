# Quick Start — Cognee Enterprise Memory Local Deployment

Use this docker-compose file to run Cognee Enterprise Memory with Cognee Upstream locally.

## Prerequisites

- Docker & Docker Compose installed
- Ports 5432, 8091, 8095 available on your machine

## Quick Start

```bash
# From this folder (Cognee-Enterprise-Memory/)

# 1. Build and start all services
docker-compose up -d

# 2. Wait for services to be healthy (~60 seconds)
docker-compose ps

# 3. Verify services are running
curl http://localhost:8091/health        # Cognee Upstream
curl http://localhost:8095/health        # Enterprise Memory

# 4. Open the UI in your browser
open http://localhost:8095/
# or
start http://localhost:8095/             # Windows

# 5. Stop all services
docker-compose down

# 6. Cleanup (remove volume data)
docker-compose down -v
```

---

## Services

### **PostgreSQL** (:5432)
- Database: `cognee_db`
- Schemas: `cognee` (upstream), `em` (enterprise-memory)
- User: `postgres` / Password: `postgres123`
- Volume: `cognee_postgres_data` (persists across restarts)

### **Cognee Upstream** (:8091)
- API: `http://localhost:8091`
- Health: `http://localhost:8091/health`
- Docs: `http://localhost:8091/docs`

### **Cognee Enterprise Memory** (:8095)
- API: `http://localhost:8095`
- Health: `http://localhost:8095/health`
- Docs: `http://localhost:8095/docs`
- UI: `http://localhost:8095/`

---

## Common Tasks

### View Logs
```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f enterprise-memory
docker-compose logs -f cognee-upstream
docker-compose logs -f postgres
```

### Execute Commands in Container
```bash
# Access postgres
docker-compose exec postgres psql -U postgres -d cognee_db

# Check database schemas
docker-compose exec postgres psql -U postgres -d cognee_db \
  -c "SELECT schema_name FROM information_schema.schemata;"

# Access Enterprise Memory container
docker-compose exec enterprise-memory /bin/sh
```

### Verify Database
```bash
# Check if 'em' schema was created
docker-compose exec postgres psql -U postgres -d cognee_db \
  -c "SELECT schema_name FROM information_schema.schemata WHERE schema_name='em';"

# List all tables in em schema
docker-compose exec postgres psql -U postgres -d cognee_db \
  -c "SELECT table_name FROM information_schema.tables WHERE table_schema='em';"
```

### Test API
```bash
# List collections (should be empty initially)
curl http://localhost:8095/api/v1/collections

# Create a collection
curl -X POST http://localhost:8095/api/v1/collections \
  -H "Content-Type: application/json" \
  -d '{
    "name": "test-collection",
    "description": "Test collection",
    "visibility": "private"
  }'

# List collections again
curl http://localhost:8095/api/v1/collections
```

### Rebuild Image
```bash
# Force rebuild Enterprise Memory image
docker-compose build --no-cache enterprise-memory

# Rebuild and restart
docker-compose up -d --build enterprise-memory
```

### Reset Everything
```bash
# Stop and remove all containers, networks, volumes
docker-compose down -v

# Restart fresh
docker-compose up -d
```

---

## Configuration

### Environment Variables

Edit `docker-compose.yml` under `enterprise-memory` → `environment` to customize:

| Variable | Default | Purpose |
|----------|---------|---------|
| `EM_PORT` | `8095` | Port for Enterprise Memory |
| `EM_RATE_LIMIT_PER_MINUTE` | `120` | Requests per minute limit |
| `EM_RATE_LIMIT_MAX_CONCURRENT` | `32` | Max concurrent requests |
| `COGNEE_UPSTREAM_AUTH_PASSWORD` | `enterprise_memory_password_change_me` | Upstream service password |
| `EM_RUN_IMPROVE_AFTER_COGNIFY` | `true` | Run improve pass after cognify |

### Connecting to External Postgres

If you have a separate Postgres instance, update:

```yaml
# In docker-compose.yml, change EM_DB_DSN:
environment:
  EM_DB_DSN: postgresql://USER:PASS@your-postgres-host:5432/cognee_db
```

And comment out the `postgres` service:

```yaml
# postgres:
#   image: postgres:15-alpine
#   ...
```

### Connecting to External Upstream Cognee

If you have a separate upstream Cognee instance, update:

```yaml
# In docker-compose.yml, change COGNEE_UPSTREAM_URL:
environment:
  COGNEE_UPSTREAM_URL: http://your-upstream-host:8091
```

And comment out the `cognee-upstream` service.

---

## Troubleshooting

### Services won't start
```bash
# Check service logs
docker-compose logs

# Verify ports are not in use
lsof -i :5432  # postgres
lsof -i :8091  # upstream
lsof -i :8095  # enterprise-memory
```

### Database connection refused
```bash
# Make sure postgres is healthy
docker-compose ps

# Wait for postgres health check
sleep 30
docker-compose up -d
```

### Enterprise Memory can't reach upstream
```bash
# Verify upstream is running
curl http://localhost:8091/health

# Check network connectivity inside EM container
docker-compose exec enterprise-memory curl http://cognee-upstream:8091/health
```

### Schema 'em' not created
```bash
# Check logs
docker-compose logs enterprise-memory | grep -i schema

# Manually create it
docker-compose exec postgres psql -U postgres -d cognee_db \
  -c "CREATE SCHEMA IF NOT EXISTS em;"
```

### Out of memory or performance issues
Increase Docker Desktop memory allocation:
- macOS: Docker Desktop → Settings → Resources → Memory
- Windows: Docker Desktop → Settings → Resources → Memory
- Linux: Adjust Docker daemon config

Or reduce concurrency in `docker-compose.yml`:
```yaml
EM_RATE_LIMIT_MAX_CONCURRENT: 16  # default 32
EM_ANYIO_THREADS: 32              # default 64
```

---

## Next Steps

1. ✅ Verify services are running: `docker-compose ps`
2. ✅ Test API: `curl http://localhost:8095/api/v1/collections`
3. ✅ Open UI: `http://localhost:8095/`
4. ✅ Create a collection and upload files
5. ✅ Run cognify to build the knowledge graph
6. ✅ View the graph in the Knowledge Graph tab

---

## Support

- **API Documentation**: `http://localhost:8095/docs` (Swagger UI)
- **Main README**: [README.md](README.md)
- **Deployment Guide**: [DEPLOYMENT_ECS.md](DEPLOYMENT_ECS.md)
- **Configuration**: [.env.example](.env.example)
