# ARC Local Dev Setup

This document covers how to set up the **ARC (Accenture Reinvention Console)** pipeline locally, including creating the tenant, ingesting companion data into Milvus, and testing retrieval.

---

## Overview

The ARC pipeline uses **two data layers**:

| Layer | Data | Storage | How populated |
|-------|------|---------|---------------|
| **Vector search** (Steps 2–3) | Companion text derived from JSON | Milvus (`_em_arc_arc_en_embeddings`) | `ingest_arc_companions.py` |
| **Companion data** (Step 5) | Raw JSON files | Filesystem (`data/arc/`) | Ships with codebase — no ingestion needed |

The `data/arc/` directory contains:
- `companions/` — 147 solution JSON files (e.g. `advanced-ai.json`, `responsible-ai.json`)
- `assets/` — 1,558 asset JSON files

These are read **directly from disk at query time** by `services/arc/companion_loader.py`. Only the text-derived embeddings need to be ingested into Milvus.

---

## Prerequisites

- Docker stack running (`docker compose up -d`)
- `.env` file configured with `LITELLM_PROXY_URL` and `LITELLM_API_KEY`
- Python venv active (`source venv/bin/activate`)

---

## Step 1: Create the ARC Tenant

```bash
source venv/bin/activate && \
PYTHONPATH=. python dev_setup/create_tenant.py \
  --tenant-id em_arc \
  --context arc \
  --name "ARC Tenant" \
  --model sonnet-4-5 \
  --retrieval hybrid \
  --chunking paragraph
```

This creates a row in `em_tenant_configs` and a LiteLLM team for `em_arc/arc`. Verify:

```bash
docker exec -i em_postgres psql -U postgres -d enterprise_memory \
  -c "SELECT tenant_id, classification_context, model_name, retrieval_method FROM em_tenant_configs WHERE tenant_id='em_arc';"
```

---

## Step 2: Ingest ARC Companions into Milvus

The ingestion script (`dev_setup/ingest_arc_companions.py`) converts each companion JSON to plain text using the same `build_companion_summary()` logic used by the ARC pipeline, then POSTs it to `/v1/ingestions` with `source_id=<slug>`.

### Quick test (5 companions)

```bash
source venv/bin/activate && \
PYTHONPATH=. python dev_setup/ingest_arc_companions.py \
  --base-url http://localhost:8000
```

### Full ingestion (all 147 companions)

```bash
source venv/bin/activate && \
PYTHONPATH=. python dev_setup/ingest_arc_companions.py \
  --all --base-url http://localhost:8000
```

### Full ingestion including assets (147 companions + 1,558 assets)

> **Warning:** ~1,700 HTTP calls + embedding calls. Takes ~30–60 minutes.

```bash
source venv/bin/activate && \
PYTHONPATH=. python dev_setup/ingest_arc_companions.py \
  --all --assets --base-url http://localhost:8000
```

Wait ~30–60 seconds after the script finishes for the Kafka consumer to process all events.

---

## Step 3: Verify the Milvus Collection

```bash
source venv/bin/activate && python -c "
from pymilvus import connections, utility, Collection
connections.connect(uri='http://localhost:19530', token='<MILVUS_TOKEN from .env>')
cols = utility.list_collections()
print('All collections:', cols)
if '_em_arc_arc_en_embeddings' in cols:
    c = Collection('_em_arc_arc_en_embeddings')
    c.load()
    print(f'ARC vectors: {c.num_entities}')
    for idx in c.indexes:
        print(f'  Index: {idx.field_name} | {idx.params.get(\"index_type\")} | {idx.params.get(\"metric_type\")}')
"
```

Expected output after full companion ingestion: **~500–1,000 vectors** (147 companions × ~5–7 chunks each).

---

## Step 4: Test ARC Retrieval

```bash
curl -X POST http://localhost:8000/v1/retrieval \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <LITELLM_API_KEY from .env>" \
  -H "tenant-id: em_arc" \
  -H "classification-context: arc" \
  -H "language: en" \
  -d '{
    "search_query": "AI-led digital transformation for financial services",
    "chunk_limit": 10,
    "arc_retrieval": true
  }' | python3 -m json.tool
```

A successful ARC response includes:
- `entities` — ranked list of solution/asset slugs with confidence scores
- `chunks` — raw matching text chunks from Milvus
- `pipeline_metadata` — step latencies and query optimization info

---

## ARC Pipeline Steps (Reference)

```
Step 1:  Query optimization  — LLM rewrites the user query
Step 1b: Dual-query          — Original + optimized query both searched
Step 2:  Vector retrieval    — Milvus hybrid search (HNSW + BM25) → chunks
Step 3:  Entity identification — Group chunks by source_id (slug)
Step 4:  LLM entity selection — LLM picks most relevant entities from candidates
Step 5:  Companion loading   — Read data/arc/{companions|assets}/{slug}.json from disk
Step 6:  Companion summary   — Build LLM-injectable text per entity
Step 7:  Package result      — Return entities + chunks + metadata
```

Steps 2–3 require Milvus (populated by this ingestion).  
Step 5 reads JSON files directly from disk — always available, no ingestion required.

---

## Data Flow

```
dev_setup/ingest_arc_companions.py
    ↓  reads companions/*.json
    ↓  converts to text via _build_solution_text()
    ↓  POST /v1/ingestions  (source_id=slug, tenant=em_arc, context=arc)
    ↓  Kafka event → em_kafka_consumer_1
    ↓  Cohere embed-multilingual-v3 embeddings (via remote LiteLLM)
    ↓  stored in Milvus: _em_arc_arc_en_embeddings

At retrieval time:
POST /v1/retrieval (arc_retrieval=true)
    → ARC pipeline Steps 1–4 use Milvus
    → ARC pipeline Step 5 reads data/arc/companions/{slug}.json from disk
    → returns enriched entities with companion summaries
```

---

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `Tenant em_arc/arc not found` | Tenant not created | Run Step 1 |
| `Collection _em_arc_arc_en_embeddings not found` | Not yet ingested | Run Step 2 |
| `ARC entities: []` | Companion text not in Milvus or similarity too low | Check `similarity_threshold`, re-ingest |
| `Companion data not found for solution: <slug>` | JSON file missing from `data/arc/companions/` | Add the JSON file to `data/arc/companions/` |
| `400 BadRequestError` on embedding | `dimensions` param not supported by Cohere via Bedrock | Already handled — code retries without `dimensions` |

---

## Re-ingestion

To wipe and re-ingest (e.g. after updating companion JSON files):

```bash
# 1. Delete existing ARC ingestion records
docker exec -i em_postgres psql -U postgres -d enterprise_memory \
  -c 'DELETE FROM "em_arc_arc_en_Ingestions";'

# 2. Reset Kafka offsets
docker compose stop kafka-consumer-1 app
docker exec em_kafka kafka-consumer-groups \
  --bootstrap-server kafka:9092 \
  --group enterprise-memory-ingestion-group \
  --topic document.ingestion.events \
  --reset-offsets --to-latest --execute
docker compose up -d app kafka-consumer-1

# 3. Re-run ingestion
PYTHONPATH=. python dev_setup/ingest_arc_companions.py --all
```
