# Enterprise Memory — Local Setup & MethodOne Ingestion Report

**Date:** March 31, 2026  
**Author:** Nitin Joseph  
**Goal:** Understand EM's Milvus database for MethodOne, set up Milvus locally (non-Docker), import MethodOne content, and run the full EM stack end-to-end with real API calls.

---

## Objectives

| # | Objective | Status |
|---|-----------|--------|
| 1 | Understand EM's Milvus schema and MethodOne data model | ✅ Done |
| 2 | Set up Milvus locally without Docker | ✅ Done |
| 3 | Import MethodOne (27 SAs) into local Milvus | ✅ Done |
| 4 | Run the full EM stack locally via Docker | ✅ Done |
| 5 | Ingest all 27 SAs via `POST /v1/ingestions` | ✅ Done |
| 6 | Query via `POST /v1/retrieval` with `method_one_retrieval: true` | ✅ Done |

---

## Part 1 — Understanding the EM Milvus Schema

### Collection Naming Convention
```
_{tenant_id}_{classification_context}_{language}_embeddings
```
Example for this session: `_emtenant1_method1_en_embeddings`

### Milvus Schema (10 fields)
| Field | Type | Description |
|-------|------|-------------|
| `id` | INT64 (auto) | Primary key |
| `ingestion_id` | VARCHAR | Batch ingestion UUID |
| `document_id` | VARCHAR | Per-document UUID |
| `version` | INT64 | Document version number |
| `tenant_id` | VARCHAR | Tenant identifier |
| `chunk_id` | VARCHAR | Chunk position within document |
| `dense_vector` | FLOAT_VECTOR(1024) | Semantic embedding |
| `sparse_vector` | SPARSE_FLOAT_VECTOR | BM25 keyword index |
| `text` | VARCHAR | Raw chunk text |
| `metadata` | JSON | source_id, file_name, topic_name, etc. |
| `created_at` | VARCHAR | ISO timestamp |

### Two-Phase Retrieval (MethodOne)
When `method_one_retrieval: true`, EM does a **hybrid search**:
1. **Dense search** — cosine similarity on `dense_vector` (embedding match)
2. **Sparse search** — BM25 on `sparse_vector` (keyword match)
3. Results re-ranked and returned with `cosine_similarity` score

### Source Data
- **Location:** `src/reinvention_ai_enterprise_memory/data/method_one_summaries/`
- **27 Service Area (SA) summary `.txt` files**, each covering one Accenture practice
- Examples: `sap-core.txt`, `identity-security.txt`, `generative-ai-agent-delivery.txt`

---

## Part 2 — Local Milvus Lite Setup (Non-Docker)

**Goal:** Run Milvus locally without Docker using the embedded Milvus Lite library.

### Tools Installed
| Tool | Version | Install Method |
|------|---------|----------------|
| Python venv | `.venv_local_milvus` | `python3.13 -m venv` |
| pymilvus[milvus_lite] | latest | `pip install "pymilvus[milvus_lite]"` |
| Ollama | latest | `brew install ollama` |
| mxbai-embed-large | 1024-dim | `ollama pull mxbai-embed-large` |

### Issues Encountered & Fixed
| Problem | Root Cause | Fix |
|---------|-----------|-----|
| `pkg_resources` missing | Python 3.14 incompatible | Recreated venv with Python 3.13 + `setuptools<72` |
| Ollama 400 error | Wrong endpoint `/api/embed` | Changed to `/api/embeddings` with `prompt` key |
| Ollama 500 on long text | mxbai-embed-large 512-token limit | Truncated input to 1800 characters |

### Scripts Created
- `spikes/local_milvus_methodone/import_method_one.py` — imports all 27 SAs into Milvus Lite  
- `spikes/local_milvus_methodone/query_method_one.py` — queries the local collection  
- `spikes/local_milvus_methodone/method_one_local.db` — Milvus Lite embedded database file  

### Import Result
- **27 SA documents** imported into collection `_emmethodone_guidelines_en_embeddings`  
- **Embeddings:** 1024-dim via Ollama `mxbai-embed-large` at `http://localhost:11434/api/embeddings`

---

## Part 3 — Local Milvus Lite Query Tests

Five queries run against the local database with accurate results:

| Query | Top Result | Score |
|-------|-----------|-------|
| "SAP ERP modernization" | `sap-core` | ~0.77 |
| "cloud migration to AWS" | `application-migration-modernization-rehosting` | high |
| "generative AI agents" | `generative-ai-agent-delivery` | high |
| "identity and access management" | `identity-security` | high |
| "data platform modernization lakehouse" | `data-platform-modernization` | high |

---

## Part 4 — Full EM Stack Setup via Docker (Colima)

**Goal:** Run the actual production EM codebase locally since Docker Desktop was unavailable.

### Tools Installed
| Tool | Purpose | Install Method |
|------|---------|----------------|
| Colima | Free Docker runtime (no Docker Desktop) | `brew install colima` |
| Docker CLI | Docker client | `brew install docker` |
| docker-compose plugin | Compose support | via Homebrew |

**Colima start command:**
```bash
colima start --cpu 4 --memory 8 --disk 60
```

### Docker Compose Stack (11 Services)

| Container | Port(s) | Role |
|-----------|---------|------|
| `em_app` | 8000 | FastAPI — main EM application |
| `em_kafka` | 9092-9093 | Message broker for async ingestion |
| `em_kafka_consumer_1` | — | Kafka consumer: embeds & stores vectors |
| `em_postgres` | 5432 | EM application database |
| `em_redis` | 6379 | Caching layer |
| `em_minio` | 9000/9001 | Object storage for uploaded files |
| `litellm-proxy` | 4000 | LLM/embedding proxy |
| `litellm-db` | 5433 | LiteLLM metadata DB |
| `milvus-standalone` | 19530/9091 | Vector database |
| `milvus-etcd` | — | Milvus metadata store |
| `milvus-minio` | 9002/9003 | Milvus object storage |

**Start command:**
```bash
docker compose up -d
```

### Environment Configuration (`.env` changes)

| Variable | Value Set | Reason |
|----------|-----------|--------|
| `KAFKA_ENABLED` | `true` | Enable async ingestion pipeline |
| `KAFKA_BROKERS` | `kafka:9092` | Point to docker service |
| `REDIS_URL` | `redis://redis:6379/0` | Cache for app |
| `CACHE_ENABLED` | `true` | Enable Redis caching |
| `ROOT_PATH` | `""` | Fix URL routing |
| `KEYCLOAK_URL` | `https://dev01.riai-le.accenture.com/keycloak` | Match Canvas token issuer |
| `KEYCLOAK_REALM` | `riai-sec` | Match Canvas token realm |
| `KEYCLOAK_CLIENT_ID` | `canvas-backend-core` | Match Canvas token audience |
| `LITELLM_EMBEDDING_MODEL` | `ollama-embeddings` | Use Ollama instead of Bedrock |

---

## Part 5 — Tenant Creation

```bash
docker cp dev_setup/ em_app:/app/dev_setup
docker exec em_app python dev_setup/create_tenant.py \
  --tenant-id emtenant1 \
  --context method1
```

**Result:** Tenant `emtenant1` created with:
- Classification context: `method1`
- Language: `en`
- LiteLLM team key: `sk-Av_W7Ww-...` (generated)
- Milvus collection: `_emtenant1_method1_en_embeddings`

---

## Part 6 — Authentication Setup

### Issue
Token from Canvas (`audience: canvas-backend-core`) was rejected because EM was configured with `audience: ent-mem-backend-core`.

### Fix
Updated `.env` to match the Canvas token's issuer/audience, then force-recreated the app container:
```bash
docker compose up -d --force-recreate app kafka-consumer-1
```

### Token Details
- **Issuer:** `https://dev01.riai-le.accenture.com/keycloak/realms/riai-sec`
- **Audience:** `canvas-backend-core`
- **Realm:** `riai-sec`
- **User:** Nitin Joseph (`nitin.joseph@accenture.com`)
- **Role:** `manager`
- **Expiry:** ~5 minutes (short-lived; must be refreshed from Canvas UI)

---

## Part 7 — Embedding Model Setup (LiteLLM → Ollama)

### Problem
EM uses `cohere.embed-multilingual-v3` via LiteLLM → AWS Bedrock. The AWS credentials in `.env` were invalid for Bedrock.

### Solution
Registered a new model in LiteLLM pointing to local Ollama (`mxbai-embed-large`, 1024-dim — same dimensionality as Cohere):

```bash
curl -X POST http://localhost:4000/model/new \
  -H "Authorization: Bearer litellm-master-key-2026" \
  -H "Content-Type: application/json" \
  -d '{
    "model_name": "ollama-embeddings",
    "litellm_params": {
      "model": "ollama/mxbai-embed-large",
      "api_base": "http://host.docker.internal:11434"
    }
  }'
```

Then set `LITELLM_EMBEDDING_MODEL=ollama-embeddings` in `.env` and restarted the stack.

**Verified:** Returned 1024-dim embeddings via `POST http://localhost:4000/v1/embeddings`

---

## Part 8 — Ingestion of All 27 SA Files

### Command
```bash
TOKEN=$(cat .token)
for f in src/reinvention_ai_enterprise_memory/data/method_one_summaries/*.txt; do
  slug=$(basename "$f" .txt)
  curl -s -X POST http://localhost:8000/v1/ingestions \
    -H "Authorization: Bearer $TOKEN" \
    -H "tenant-id: emtenant1" \
    -H "classification-context: method1" \
    -H "language: en" \
    -F "files=@$f" \
    -F "source_id=$slug"
  sleep 0.3
done
```

### API Response (example — `sap-core`)
```json
{
  "ingestion_id": "a6294796-52aa-4fd7-b382-f26f0ce71bc2",
  "ingestion_status": "PENDING",
  "tenant_id": "emtenant1",
  "classification_context": "method1",
  "language": "en",
  "source_id": "sap-core",
  "collection_name": "_emtenant1_method1_en_embeddings",
  "total_documents": 1,
  "successful_uploads": 1,
  "kafka_published": true
}
```

### Ingestion Pipeline Flow
```
POST /v1/ingestions
   → File uploaded to MinIO (emtenant1/method1/en/...)
   → Event published to Kafka
   → Kafka consumer picks up event
   → Text chunked (semantic splitting)
   → Chunks sent to LiteLLM → Ollama → 1024-dim embeddings
   → Vectors inserted into Milvus
   → Status updated to COMPLETED in PostgreSQL
```

### Final Ingestion Results (PostgreSQL)

| Service Area | Status | Chunks |
|-------------|--------|--------|
| application-managed-services | COMPLETED | 41 |
| application-migration-modernization-rehosting | COMPLETED | 18 |
| application-migration-modernization-replatforming | COMPLETED | 20 |
| art-reinvention | COMPLETED | 41 |
| continuous-threat-exposure-management-ctem | COMPLETED | 31 |
| cost-productivity-reinvention | COMPLETED | 21 |
| custom-software-development | COMPLETED | 17 |
| custom-software-development-agile | COMPLETED | 26 |
| data-platform-migration-rehosting | COMPLETED | 16 |
| data-platform-migration-replatforming | COMPLETED | 20 |
| data-platform-modernization | COMPLETED | 18 |
| dynamics-365-erp-implementation | COMPLETED | 13 |
| ecommerce-implementation | COMPLETED | 14 |
| generative-ai-agent-delivery | COMPLETED | 16 |
| identity-security | COMPLETED | 33 |
| infrastructure-managed-services | COMPLETED | 46 |
| infrastructure-vulnerability-management | COMPLETED | 20 |
| journey-reinvented-operations | COMPLETED | 20 |
| manufacturing-execution-systems | COMPLETED | 17 |
| operations-managed-services | COMPLETED | 16 |
| oracle-fusion-transformation | COMPLETED | 15 |
| product-lifecycle-management-transformation | COMPLETED | 18 |
| responsible-ai | COMPLETED | 17 |
| salesforce-value-transformation-delivery | COMPLETED | 17 |
| sap-core | COMPLETED | 17 |
| transformation-strategy-integrated-roadmap | COMPLETED | 9 |
| unified-approach-managed-services | COMPLETED | 26 |

**Total vectors in Milvus:** **1,174**  
*(Note: duplicates exist from retry runs; unique SA documents = 27)*

---

## Part 9 — Retrieval Tests

### Test 1 — SAP ERP Modernization

```bash
curl -s -X POST http://localhost:8000/v1/retrieval \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -H "tenant-id: emtenant1" \
  -H "classification-context: method1" \
  -H "language: en" \
  -d '{
    "search_query": "We need to modernize our SAP ERP system",
    "chunk_limit": 5,
    "method_one_retrieval": true
  }'
```

**Result:**
```json
{
  "search_query": "We need to modernize our SAP ERP system",
  "total_results": 5,
  "chunks": [
    {
      "source_id": "sap-core",
      "cosine_similarity": 0.7712936401367188,
      "similarity_percentage": 77.13,
      "chunk_text": "to completely redesign of their core SAP system and move towards latest SAP ERP (Enterprise Resource Planning) system..."
    },
    {
      "source_id": "sap-core",
      "cosine_similarity": 0.7515006065368652,
      "similarity_percentage": 75.15,
      "chunk_text": "reengineering of business, processes and workflows. Move from current ERP to SAP..."
    }
  ]
}
```
✅ Correct — top results from `sap-core.txt`

---

### Test 2 — Cloud Security & Identity

```bash
curl -X POST http://localhost:8000/v1/retrieval \
  -d '{"search_query": "cloud security and identity management for enterprise", "chunk_limit": 3, "method_one_retrieval": true}'
```

**Result:**
```
identity-security (78.8%): identitiesAccelerateUnlock business value through risk-aware access controls...
identity-security (76.9%): capabilitiesAdopt Zero Trust and least-privilege models...
identity-security (74.9%): customers, partners, and non-human identities across hybrid and cloud environments...
```
✅ Correct — all 3 results from `identity-security.txt`

---

## Summary

| Component | State |
|-----------|-------|
| Local Milvus Lite | ✅ Running, 27 SAs imported |
| Ollama (mxbai-embed-large) | ✅ Running at localhost:11434 |
| Colima (Docker runtime) | ✅ Running, 4 CPU / 8 GB |
| Full docker-compose stack | ✅ All 11 services healthy |
| Tenant `emtenant1/method1` | ✅ Created |
| LiteLLM embedding model | ✅ `ollama-embeddings` → Ollama |
| Ingestion pipeline | ✅ 27 SAs / 1,174 vectors in Milvus |
| Retrieval API | ✅ `method_one_retrieval: true` returning correct results |

### Key Architecture Decisions Made
- **Colima** used instead of Docker Desktop (free, works on Accenture machines)
- **Ollama `mxbai-embed-large`** used instead of Bedrock Cohere (same 1024-dim, works locally, no AWS creds needed)
- **Canvas token** (`dev01.riai-le.accenture.com`, `riai-sec`, `canvas-backend-core`) used for auth — EM Keycloak config updated to match

### Known Limitations
1. **BM25 sparse index missing** — The Milvus collection was auto-created without the BM25 function mapping. Hybrid search falls back to dense-only. To fix: drop and recreate the collection with proper schema.
2. **Token expiry** — Canvas tokens expire in ~5 minutes. A fresh token is needed for each session.
3. **Duplicate ingestion records** — Due to retry runs, some SAs have 2-3 records in PostgreSQL. Only the `is_latest=true` records matter for retrieval.
4. **LiteLLM model not persisted** — The `ollama-embeddings` model was registered via API (stored in litellm-db). If `litellm-db` volume is deleted, the model registration will be lost. To persist, add it to `dev_setup/litellm.yaml`.
