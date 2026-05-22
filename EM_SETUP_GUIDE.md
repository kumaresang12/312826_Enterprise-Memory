# Enterprise Memory (EM) Setup Guide

## Quick Start: First-Time Setup

### Prerequisites
- macOS with Colima installed
- Docker Desktop or Colima for container orchestration
- Access to remote LiteLLM server (https://dev01.riai-le.accenture.com/litellm)
- Git clone the EM repo : https://github.com/Accenture-NEU/312826_Enterprise-Memory

---

## Important: Disabling Keycloak Authentication

For development/testing purposes, Keycloak authentication is disabled by setting `KEYCLOAK_ENABLED=false` in the `.env` file. This allows API requests without Bearer tokens.

The application code in `src/reinvention_ai_enterprise_memory/app.py` has been modified to:
- Skip `AuthShimMiddleware` when `KEYCLOAK_ENABLED=false`
- Use `get_optional_token_claims()` instead of `get_token_claims()` for all endpoints
- Return `None` for authorization checks when auth is disabled

**For production use**, set `KEYCLOAK_ENABLED=true` and configure the Keycloak parameters in `.env`.

---

## Step 1: Start Colima (macOS Docker Environment)

```bash
# Start Colima with sufficient resources (6GB RAM, 4 CPUs minimum)
colima start --memory 6 --cpu 4

# Verify Colima is running
colima status
```

---

## Step 2: Configure Environment Variables

Edit the `.env` file in the project root:

```bash
cd /path/to/312826_Enterprise-Memory

# Key configurations to verify/update:
# 1. Database connection (use 'postgres' service name, not localhost)
DATABASE_URL=postgresql://postgres:postgres@postgres:5432/enterprise_memory
POSTGRES_HOST=postgres

# 2. Remote LiteLLM server URL
LITELLM_PROXY_URL=https://dev01.riai-le.accenture.com/litellm

# 3. Disable authentication for development
KEYCLOAK_ENABLED=false

# 4. Kafka and Redis endpoints (use service names)
KAFKA_BROKERS=kafka:9092
REDIS_URL=redis://redis:6379/0
```

---

## Step 3: Start Docker Services

```bash
# Build and start all services
docker-compose up -d

# Verify all containers are running (should see: em_app, em_postgres, em_redis, em_kafka, milvus-standalone, em_minio)
docker ps

# Check EM application logs
docker logs em_app -f
```

**Expected services:**
- `em_app` - FastAPI application (port 8000)
- `em_postgres` - PostgreSQL database (port 5432)
- `em_redis` - Redis cache (port 6379)
- `em_kafka` - Kafka message broker (port 9092)
- `milvus-standalone` - Vector database (port 19530)
- `em_minio` - Object storage (port 9000)

---

## Step 4: Create Tenant Configuration

```bash
# Execute the tenant configuration SQL script
# (The create_tenant_fixed.sql file is included in the repository)
cat create_tenant_fixed.sql | docker exec -i em_postgres psql -U postgres -d enterprise_memory

# Verify tenant was created
echo "SELECT tenant_id, classification_context, model_name FROM em_tenant_configs;" | \
  docker exec -i em_postgres psql -U postgres -d enterprise_memory

# Expected output: emtenant1 | method1 | google.gemma-3-27b-it

# Optional: Update model to sonnet-4-5 if preferred
echo "UPDATE em_tenant_configs SET model_name='sonnet-4-5' WHERE tenant_id='emtenant1';" | \
  docker exec -i em_postgres psql -U postgres -d enterprise_memory
```

**Note:** The `create_tenant_fixed.sql` script creates a tenant with:
- Tenant ID: `emtenant1`
- Classification Context: `method1`
- Language: `en`
- Embedding Model: `cohere.embed-multilingual-v3`
- LLM Model: `google.gemma-3-27b-it` (can be changed to `sonnet-4-5`)
- Remote LiteLLM URL: `https://dev01.riai-le.accenture.com/litellm`

---

## Step 5: Test the Setup

### Test 1: Health Check
```bash
curl http://localhost:8000/
# Expected: {"status":"healthy","version":"2.0.0"}
```

### Test 2: Check Milvus Data
```bash
docker exec -i em_app python3 -c "
from pymilvus import connections, utility
connections.connect(host='milvus-standalone', port='19530')
print('Collections:', utility.list_collections())
"
```

### Test 3: Test Retrieval (if data exists)
```bash
curl -s http://localhost:8000/v1/retrieval -X POST \
  -H "Content-Type: application/json" \
  -H "tenant-id: emtenant1" \
  -H "classification-context: method1" \
  -H "language: en" \
  -H "x-transactionId: $(uuidgen)" \
  -d '{
    "search_query": "application migration",
    "chunk_limit": 5
  }' | python3 -m json.tool
```

---

## Step 6: Ingest Sample Data (Optional)

```bash
# Upload a document via the ingestion API
curl -X POST http://localhost:8000/v1/ingestion \
  -H "tenant-id: emtenant1" \
  -H "classification-context: method1" \
  -H "language: en" \
  -F "file=@/path/to/your/document.txt"

# Check ingestion status
# The response will include an ingestion_id - use it to check status
curl http://localhost:8000/v1/ingestion/<ingestion_id>/status \
  -H "tenant-id: emtenant1" \
  -H "classification-context: method1"
```

---

## Troubleshooting

### Container Issues
```bash
# Restart specific service
docker-compose restart em_app

# View logs
docker logs em_app --tail 100 -f

# Rebuild after code changes
docker-compose build app
docker-compose up -d app
```

### Database Issues
```bash
# Access PostgreSQL console
docker exec -it em_postgres psql -U postgres -d enterprise_memory

# List all tables
\dt

# Check tenant configs
SELECT * FROM em_tenant_configs;
```

### Resource Issues
```bash
# Check Colima resources
colima status

# Restart with more resources
colima stop
colima start --memory 8 --cpu 6
```

### Clear Cache
```bash
# Clear Redis cache
docker exec -it em_redis redis-cli FLUSHALL
```

---

## Common Issues & Solutions

| Issue | Solution |
|-------|----------|
| Container exit code 137 (OOM) | Increase Colima memory: `colima start --memory 8` |
| "Connection refused" to postgres | Use service name `postgres` not `localhost` in .env |
| LiteLLM 400 errors | Verify `model_name` in tenant config matches available models |
| Authentication errors | Set `KEYCLOAK_ENABLED=false` in .env |
| No results from retrieval | Check if data exists in Milvus collection |

---

## Next Steps

1. **Ingest Documents**: Use the `/v1/ingestion` endpoint to upload documents
2. **Test Retrieval**: Query ingested content via `/v1/retrieval`
3. **Monitor Logs**: Keep `docker logs em_app -f` running to see real-time activity
4. **Configure LiteLLM**: Ensure your remote LiteLLM server has required models configured

---

## Useful Commands

```bash
# Stop all services
docker-compose down

# Stop and remove volumes (fresh start)
docker-compose down -v

# View all container logs
docker-compose logs -f

# Check Milvus collection stats
docker exec -i em_app python3 -c "
from pymilvus import connections, Collection
connections.connect(host='milvus-standalone', port='19530')
col = Collection('_emtenant1_method1_en_embeddings')
col.load()
print(f'Total vectors: {col.num_entities}')
"
```

---

**Setup Complete!** 🎉

Your Enterprise Memory instance is now running and ready to ingest and retrieve documents.
