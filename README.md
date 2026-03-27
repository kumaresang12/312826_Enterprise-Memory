# Welcome to the Enterprise Memory Module of ReInvention.AI Platform

Enterprise Memory is a governed enterprise knowledge management product:
- A Memory Store of versioned “memory objects” representing durable organizational knowledge (facts/decisions/summaries/snippets/templates/references).
- A Vector Retrieval Plane backed by Milvus, supporting vector search plus strict metadata + ACL filtering.
- A Prompt Library for versioned prompt assets (namespaces, immutable versions, activation pointers, policy annotations).
- A Vector Cache to reduce retrieval latency/cost and stabilize behavior under load, without bypassing policy.
- Governance + Evidence: residency fences, deletion semantics across metadata+Milvus+cache, audit event coverage, and evidence outputs for regulated customers.
It is independently marketable as:
- “Enterprise RAG foundation (governed, auditable, region-pinned)”
- “Prompt+Memory management platform”
- “Vector search + compliance evidence product”

## Repository Overview
This repository is structured to ensure seamless navigation and quick access to relevant production code. It is maintained with a focus on clarity, organization, and adherence to best practices.

### Key Features:
- **Source Code Only**: This repository is strictly for source code. Please avoid committing any artifacts.
- **Branching Strategy**: We follow a structured branching model with the following branches ([DevOps principles](https://acn-reinvention-ai.atlassian.net/wiki/spaces/RIAI/pages/51183640/DevOps+principles)):
  - `dev`: For ongoing development.
  - `release`: For preparing production-ready releases.
  - `main`: The stable branch for production.
  - Additional version-related branches may be introduced post-General Availability (GA).
- **Code Ownership**: The `CODEOWNERS` file defines the responsible individuals or teams for maintaining the repository and ensuring compliance with established rules.
- **Dynamic Application Scans**: Bruno collections are maintained in a dedicated folder to support dynamic application scanning needs.

## Development Guidelines
- Follow the [DevOps principles of the ReInvention.AI platform](DevOps principles - Reinvention_AI - Confluence).
- Keep the repository clean and organized for efficient collaboration.
- Leverage templates and actions from the following resources:
  - [Architecture Blueprints](https://github.com/Accenture-NEU/312826_architecture_blueprints)
  - [CI/CD Actions](https://github.com/Accenture-NEU/312826_ci-cd)

## Continuous Integration (CI) Pipeline
As a contributor, you are responsible for the CI pipeline. Ensure that all changes are matching the guidelines in each static branch. Inform the `neu.riai.devops` team about any newly added artifacts that require deployment pipelines into environments.

---

Thank you for contributing to the Enterprise Memory Module! Your work helps us build a reliable and scalable data management system.

---

# Enterprise Memory ETL System

**Version:** 2.0.0  
**Last Updated:** January 20, 2026  
**Architecture:** Document Ingestion & Retrieval with Vector Similarity Search

---

## Table of Contents

1. [System Overview](#system-overview)
2. [Architecture](#architecture)
3. [Key Features](#key-features)
4. [Technology Stack](#technology-stack)
5. [Database Schema](#database-schema)
6. [API Endpoints](#api-endpoints)
7. [Configuration](#configuration)
8. [Setup & Installation](#setup--installation)
9. [Usage Examples](#usage-examples)
10. [Docker Deployment](#docker-deployment)
11. [Troubleshooting](#troubleshooting)

---

## System Overview

Enterprise Memory ETL System is a production-grade document ingestion and
retrieval platform that:

- Ingests documents (PDF, DOCX, TXT) with multi-tenant isolation
- Parses, chunks, and generates embeddings using AI models
- Stores embeddings in AWS RDS PostgreSQL with pgvector for similarity search
- Retrieves similar content using vector similarity (cosine distance)
- Supports versioning, source tracking, and multi-classification contexts

### Core Capabilities

✅ **Multi-Tenancy**: Dynamic table naming per tenant/context/language  
✅ **Classification Contexts**: Different configurations per context (SOP, FAQ,
Policy, etc.)  
✅ **Source Tracking**: Track which use case/source each document belongs to  
✅ **Version Control**: Track document versions with `is_latest` flag  
✅ **Vector Similarity Search**: Cosine similarity using pgvector  
✅ **Configurable Chunking**: Paragraph, sentence, fixed-size, meaningful,
recursive  
✅ **Background Processing**: FastAPI BackgroundTasks for async ETL  
✅ **LiteLLM Integration**: HTTP-only proxy for embeddings (Bedrock Cohere)  
✅ **Optional Authorization**: Header provisioned for future JWT/OAuth
implementation

---

## Architecture

### High-Level Architecture

```
┌─────────────────────────────────────────────────┐
│ Client (Bruno, API Client, UI)                  │
└────────────────┬────────────────────────────────┘
                 │ HTTP/REST
                 ▼
┌─────────────────────────────────────────────────┐
│ FastAPI Application (Port 8000)                 │
│ - Ingestion Service                             │
│ - Retrieval Service                             │
│ - Background Task Processing                    │
└────────┬────────────────────────────────┬───────┘
         │                                │
         │ Embeddings (1024-dim)          │ SQL + Vector Search
         ▼                                ▼
┌─────────────────────┐    ┌──────────────────────────────┐
│ LiteLLM Proxy       │    │ AWS RDS PostgreSQL           │
│ (Port 4000)         │    │ - <your-db-name> database    │
│ - Bedrock Cohere    │    │ - pgvector extension         │
│ - embed-english-v3  │    │ - Dynamic multi-tenant tables│
└─────────────────────┘    └──────────────────────────────┘
```

### Dynamic Table Naming

Tables are created per tenant/context/language combination:

**Ingestion Tables:**

- Format: `{tenant_id}_{classification_context}_{language}_Ingestions`
- Example: `EMtenant1_SOP_EN_Ingestions`

**Chunks Tables:**

- Format: `{tenant_id}_{classification_context}_{language}_Ingestions_Chunks`
- Example: `EMtenant1_SOP_EN_Ingestions_Chunks`

### Data Flow

**Ingestion Flow:**

```
1. Upload Document (PDF/DOCX/TXT)
2. Parse Document → Extract text
3. Chunk Text → Based on strategy (paragraph/sentence/etc.)
4. Generate Embeddings → LiteLLM → Bedrock Cohere
5. Store in Database → Ingestion + Chunks tables
6. Return Ingestion ID & Status
```

**Retrieval Flow:**

```
1. Receive Search Query
2. Generate Query Embedding → LiteLLM
3. Vector Similarity Search → pgvector cosine similarity
4. Filter by Threshold & Optional source_id
5. Return Paginated Results with Similarity Scores
```

---

## Key Features

### 1. Multi-Tenancy

- **Dynamic Tables**: Each tenant/context/language gets separate tables
- **Data Isolation**: No cross-tenant data access
- **Composite Primary Key**: `(tenant_id, classification_context)`

### 2. Classification Contexts

Different contexts can have different configurations:

```python
{
  "SOP": {
    "chunking_strategy": "paragraph",
    "chunk_size": 512,
    "chunk_overlap": 50
  },
  "FAQ": {
    "chunking_strategy": "sentence",
    "chunk_size": 256,
    "chunk_overlap": 25
  }
}
```

### 3. Source Tracking

- **source_id**: Optional field to track document source/use case
- **Retrieval Filtering**: Filter results by source_id
- **Use Cases**: Track A/B tests, different data sources, version branches

### 4. Version Control

- **Version Number**: Auto-incrementing for each document
- **is_latest Flag**: Marks the current active version
- **Amendment Support**: Upload new version with same `ingestion_id`
- **Version Query**: Get specific version via query parameter

### 5. Vector Similarity Search

- **Cosine Similarity**: `1 - (embedding <=> query_embedding)`
- **Similarity Threshold**: Configurable (0-100%)
- **Typical Scores**:
  - 50-60%: Good semantic match
  - 60-70%: Very good match
  - 70%+: Near-exact match
- **Pagination**: Configurable results per page

---

## Technology Stack

### Backend

- **Python 3.11+**: Core programming language
- **FastAPI 0.115.0+**: Modern async web framework
- **Uvicorn**: ASGI server with auto-reload
- **Pydantic**: Data validation and settings management

### Database

- **AWS RDS PostgreSQL 15+**: Managed database service
- **pgvector Extension**: Vector similarity search
- **SQLAlchemy**: ORM and query builder
- **psycopg2**: PostgreSQL adapter

### AI/ML

- **LiteLLM**: Unified LLM proxy (HTTP-only mode)
- **AWS Bedrock**: AI model access
- **Cohere embed-english-v3**: 1024-dimension embeddings

### Document Processing

- **PyMuPDF (fitz)**: PDF parsing
- **python-docx**: DOCX parsing
- **Topic Modeling**: LDA-based (optional)

### Development Tools

- **Docker & Docker Compose**: Containerization
- **Bruno**: API testing and collection
- **OpenAPI 3.0**: API documentation

---

## Database Schema

### Tenant Configuration Table

```sql
CREATE TABLE tenant_configurations (
    tenant_id VARCHAR(255) NOT NULL,
    classification_context VARCHAR(255) NOT NULL,
    chunking_strategy VARCHAR(50),
    chunk_size INTEGER DEFAULT 512,
    chunk_overlap INTEGER DEFAULT 50,
    embedding_model VARCHAR(255) DEFAULT 'cohere.embed-english-v3',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (tenant_id, classification_context)
);
```

### Dynamic Ingestion Table (per tenant/context/language)

```sql
CREATE TABLE {tenant_id}_{context}_{lang}_Ingestions (
    ingestion_id VARCHAR(255) NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    tenant_id VARCHAR(255) NOT NULL,
    classification_context VARCHAR(255) NOT NULL,
    language VARCHAR(10) NOT NULL,
    status VARCHAR(50),
    file_name VARCHAR(500),
    source_id VARCHAR(255),
    total_chunks INTEGER,
    total_topics INTEGER,
    is_latest BOOLEAN DEFAULT TRUE,
    created_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (ingestion_id, version)
);
```

### Dynamic Chunks Table (per tenant/context/language)

```sql
CREATE TABLE {tenant_id}_{context}_{lang}_Ingestions_Chunks (
    ingested_chunks_id VARCHAR(255) NOT NULL,
    chunk_id VARCHAR(255) NOT NULL,
    ingestion_id VARCHAR(255) NOT NULL,
    version INTEGER NOT NULL,
    chunk_text TEXT NOT NULL,
    chunk_embedding TEXT NOT NULL,  -- Stored as JSON array
    page_number INTEGER,
    topic_id INTEGER,
    topic_name VARCHAR(255),
    is_latest BOOLEAN DEFAULT TRUE,
    created_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (ingested_chunks_id, chunk_id)
);

-- Index for vector similarity search
CREATE INDEX idx_chunks_embedding ON {table_name}
    USING GIN ((chunk_embedding::vector));
```

---

## API Endpoints

### Base URL

- **Local**: `http://localhost:8000`
- **Docker**: `http://localhost:8000`

### 1. Health Check

```http
GET /
```

**Response:**

```json
{
  "service": "Enterprise Memory ETL System",
  "status": "healthy",
  "version": "2.0.0",
  "architecture": "Dynamic Table Naming per Tenant/Context/Language",
  "database": "AWS RDS PostgreSQL (Manual Table Management)"
}
```

### 2. Create Ingestion

```http
POST /v1/ingestions
```

**Headers:**

- `authorization` (optional): Bearer token (future provisioned)
- `tenant-id` (required): Tenant identifier (e.g., `EMtenant1`)
- `classification-context` (required): Context (e.g., `SOP`)
- `language` (required): Language code (e.g., `EN`)
- `trace-id` (optional): Request tracking ID
- `x-productCaller` (optional): Calling product/service
- `x-transactionId` (optional): Distributed transaction ID

**Body (multipart/form-data):**

- `files` (required): Document file(s)
- `ingestion_id` (optional): Existing ID for versioning
- `source_id` (optional): Source/use case identifier
- `batch_mode` (optional): Boolean for batch processing

**Response:**

```json
{
  "ingestion_id": "123e4567-e89b-12d3-a456-426614174000",
  "status": "PENDING",
  "message": "Ingestion request created successfully",
  "trace_id": "987fcdeb-51a2-43f1-b321-654321098765",
  "created_at": "2026-01-20T10:30:00Z",
  "filename": "document.pdf",
  "file_size": 2048576
}
```

### 3. Get Ingestion Status

```http
GET /v1/ingestions/{ingestion_id}?version={version}
```

**Headers:** Same as Create Ingestion

**Query Parameters:**

- `version` (optional): Specific version number (defaults to latest)

**Response:**

```json
{
  "ingestion_id": "123e4567-e89b-12d3-a456-426614174000",
  "status": "COMPLETED",
  "message": "Ingestion completed successfully",
  "created_at": "2026-01-20T10:30:00Z",
  "completed_at": "2026-01-20T10:32:15Z",
  "total_chunks": 42,
  "total_topics": 5
}
```

### 4. Retrieve Similar Documents

```http
POST /v1/retrieval
```

**Headers:** Same as Create Ingestion

**Body (application/json):**

```json
{
  "search_query": "What is the return policy?",
  "next_token": 1,
  "chunk_limit": 5,
  "filter_criteria": {
    "similarity_percentage": 20.0,
    "source_id": "use-case-001"
  }
}
```

**Response:**

```json
{
  "search_query": "What is the return policy?",
  "total_results": 12,
  "current_page": 1,
  "chunks_per_page": 5,
  "total_pages": 3,
  "chunks": [
    {
      "chunk_id": "chunk-001",
      "chunk_text": "Our return policy allows...",
      "file_name": "return_policy.pdf",
      "source_id": "use-case-001",
      "page_number": 1,
      "cosine_similarity": 0.5678,
      "similarity_percentage": 56.78,
      "version": 2,
      "ingestion_id": "123e4567-e89b-12d3-a456-426614174000"
    }
  ],
  "metadata": {
    "execution_time_ms": 245,
    "embedding_model": "cohere.embed-english-v3"
  }
}
```

---

## Configuration

### Environment Variables (.env)

```properties
# AWS RDS PostgreSQL Configuration
DATABASE_URL=postgresql://<DB_USER>:<DB_PASSWORD>@<RDS_HOST>:<RDS_PORT>/<DB_NAME>

# RDS Connection Details
RDS_HOST=<your-rds-endpoint>.rds.amazonaws.com
RDS_PORT=5432
RDS_USER=<your-db-username>
RDS_PASSWORD=<your-db-password>
RDS_DATABASE=<your-db-name>

# Vector Store Configuration
VECTOR_STORE_TYPE=aws_managed_postgres

# LiteLLM Configuration
LITELLM_PROXY_URL=http://localhost:4000

# Application Configuration
LOG_LEVEL=INFO
PORT=8000
```

### Tenant Configuration

Insert tenant configurations before ingestion:

```sql
INSERT INTO tenant_configurations
(tenant_id, classification_context, chunking_strategy, chunk_size, chunk_overlap)
VALUES
('EMtenant1', 'SOP', 'paragraph', 512, 50),
('EMtenant1', 'FAQ', 'sentence', 256, 25);
```

---

## Setup & Installation

### Prerequisites

- Python 3.11+
- AWS RDS PostgreSQL with pgvector extension
- LiteLLM Proxy running (port 4000)
- Docker & Docker Compose (optional)

### Local Setup

1. **Clone Repository**

```bash
git clone <repository-url>
cd Enterprisememory
```

2. **Create Virtual Environment**

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install Dependencies**

```bash
pip install -r requirements.txt
```

4. **Configure Environment**

```bash
cp .env.example .env
# Edit .env with your AWS RDS credentials
```

5. **Start LiteLLM Proxy** (in separate terminal)

```bash
cd ../ReferenceLiteLLMProxy/server
python start_server.py
```

6. **Run FastAPI Application**

```bash
# Set PYTHONPATH to project root
export PYTHONPATH=.  # On Windows: $env:PYTHONPATH = "."

# With auto-reload
uvicorn src.reinvention_ai_enterprise_memory.app:app --host 0.0.0.0 --port 8000 --reload

# Or simple
python -m src.reinvention_ai_enterprise_memory.app
```

7. **Verify Server**

```bash
curl http://localhost:8000/
```

8. **Run Database Migrations (Alembic)**

```bash
# Uses DATABASE_URL from .env
alembic upgrade head

# Verify database revision
alembic current

# Optional: fail-fast verification (CI/CD friendly)
python scripts/check_migration_state.py
```

> Note: Stable schema objects are managed via Alembic. Dynamic per-tenant ingestion tables continue to be created at runtime by the ingestion repository.

---

## Usage Examples

### Example 1: Ingest New Document

```bash
curl -X POST http://localhost:8000/v1/ingestions \
  -H "tenant-id: EMtenant1" \
  -H "classification-context: SOP" \
  -H "language: EN" \
  -F "files=@document.pdf" \
  -F "source_id=use-case-001"
```

### Example 2: Create Amendment (New Version)

```bash
curl -X POST http://localhost:8000/v1/ingestions \
  -H "tenant-id: EMtenant1" \
  -H "classification-context: SOP" \
  -H "language: EN" \
  -F "files=@document_v2.pdf" \
  -F "ingestion_id=123e4567-e89b-12d3-a456-426614174000"
```

### Example 3: Check Ingestion Status

```bash
curl -X GET "http://localhost:8000/v1/ingestions/123e4567-e89b-12d3-a456-426614174000" \
  -H "tenant-id: EMtenant1" \
  -H "classification-context: SOP" \
  -H "language: EN"
```

### Example 4: Similarity Search

```bash
curl -X POST http://localhost:8000/v1/retrieval \
  -H "Content-Type: application/json" \
  -H "tenant-id: EMtenant1" \
  -H "classification-context: SOP" \
  -H "language: EN" \
  -d '{
    "search_query": "What is the return policy?",
    "next_token": 1,
    "chunk_limit": 5,
    "filter_criteria": {
      "similarity_percentage": 20.0,
      "source_id": "use-case-001"
    }
  }'
```

### Example 5: Batch Ingestion

```bash
curl -X POST http://localhost:8000/v1/ingestions \
  -H "tenant-id: EMtenant1" \
  -H "classification-context: SOP" \
  -H "language: EN" \
  -F "files=@doc1.pdf" \
  -F "files=@doc2.pdf" \
  -F "files=@doc3.pdf" \
  -F "batch_mode=true"
```

---

## Docker Deployment

### Using Docker Compose

The application uses AWS RDS PostgreSQL (external), so the docker-compose only
runs the FastAPI app.

**Start Application:**

```bash
docker-compose up --build
```

**Stop Application:**

```bash
docker-compose down
```

**View Logs:**

```bash
docker-compose logs -f app
```

### Docker Compose Architecture

```yaml
services:
  app:
    - Connects to AWS RDS (external)
    - Connects to LiteLLM on host (port 4000)
    - Exposes FastAPI on port 8000
    - Auto-reload enabled for development
```

---

## Troubleshooting

### Common Issues

#### 1. Cannot POST /v1/ingestions - 404 Not Found

**Cause:** Server not restarted after code changes

**Solution:**

```bash
# Stop server (Ctrl+C)
# Set PYTHONPATH and restart with auto-reload
export PYTHONPATH=.  # On Windows: $env:PYTHONPATH = "."
uvicorn src.reinvention_ai_enterprise_memory.app:app --host 0.0.0.0 --port 8000 --reload
```

#### 2. Cannot POST /v1/ingestions - 422 Unprocessable Entity

**Cause:** Missing required headers or file

**Solution:** Ensure all required headers are present:

- `tenant-id`
- `classification-context`
- `language`
- At least one file in `files` field

#### 3. Database Connection Error

**Cause:** Cannot connect to AWS RDS

**Solution:**

- Check `.env` file has correct RDS credentials
- Verify RDS security group allows your IP
- Test connection:
  `psql -h <your-rds-endpoint>.rds.amazonaws.com -U <your-db-username> -d <your-db-name>`

#### 4. LiteLLM Connection Error

**Cause:** LiteLLM proxy not running

**Solution:**

```bash
cd ../ReferenceLiteLLMProxy/server
python start_server.py
```

#### 5. No Results in Similarity Search

**Cause:** Similarity threshold too high

**Solution:** Lower `similarity_percentage` to 15-20%:

```json
{
  "filter_criteria": {
    "similarity_percentage": 15.0
  }
}
```

#### 6. pgvector Error: operator does not exist

**Cause:** TEXT column needs casting to vector

**Solution:** Already fixed in adapter with `::vector` cast

#### 7. Tenant Not Found Error

**Cause:** Tenant configuration not in database

**Solution:** Insert tenant config:

```sql
INSERT INTO tenant_configurations
(tenant_id, classification_context, chunking_strategy)
VALUES ('EMtenant1', 'SOP', 'paragraph');
```

---

## API Documentation

- **Interactive Docs (Swagger UI)**: http://localhost:8000/docs
- **Alternative Docs (ReDoc)**: http://localhost:8000/redoc
- **OpenAPI JSON**: http://localhost:8000/openapi.json
- **OpenAPI YAML**: See `openapi.yaml` file

---

## Testing

### Using Bruno API Client

1. Open Bruno
2. Load collection from `bruno-collection/` folder
3. Configure environment variables in `environments/Local.bru`
4. Run requests in sequence:
   - 1. Health Check
   - 2. Create Ingestion
   - 3. Get Ingestion Status
   - 4. Retrieve Documents

### Using Test Script

```bash
# Run endpoint verification
powershell -ExecutionPolicy Bypass -File test_endpoint.ps1
```

---

## Project Structure

```
Enterprisememory/
├── requirements.txt                # Python dependencies
├── Dockerfile                      # Docker image definition
├── docker-compose.yml              # Docker Compose config (AWS RDS)
├── openapi.yaml                    # OpenAPI 3.0 specification
├── .env                           # Environment variables
├── README.md                      # This file
├── REFACTORING_SUMMARY.md         # Refactoring documentation
│
├── src/                           # Source code directory
│   ├── __init__.py               # Package initialization
│   ├── app.py                    # FastAPI main application
│   │
│   ├── models/                   # Pydantic models
│   │   ├── ingestion.py         # Ingestion request/response models
│   │   ├── retrieval.py         # Retrieval request/response models
│   │   └── tenant_config.py     # Tenant configuration models
│   │
│   ├── services/                 # Business logic layer
│   │   ├── ingestion_service.py # Ingestion orchestration
│   │   └── retrieval_service.py # Retrieval orchestration
│   │
│   ├── repositories/             # Data access layer
│   │   ├── ingestion_repository.py        # Ingestion operations
│   │   └── tenant_config_repository.py    # Tenant config operations
│   │
│   ├── config/                   # Configuration
│   │   └── database.py          # Database connection config
│   │
│   └── core/                     # Core components
│       ├── etl_processor.py     # ETL orchestration
│       ├── litellm_embedding.py  # LiteLLM integration
│       │
│       ├── chunkers/            # Text chunking strategies
│       │   ├── base_chunker.py
│       │   ├── paragraph_chunker.py
│       │   ├── sentence_chunker.py
│       │   ├── fixed_size_chunker.py
│       │   ├── meaningful_chunker.py
│       │   ├── recursive_chunker.py
│       │   └── chunker_factory.py
│       │
│       ├── parsers/             # Document parsers
│       │   ├── base_parser.py
│       │   ├── fitz_parser.py  # PDF parser (PyMuPDF)
│       │   ├── tesseract_parser.py  # OCR parser
│       │   └── parser_factory.py
│       │
│       ├── topic_modelers/      # Topic modeling
│       │   ├── base_topic_modeler.py
│       │   ├── lda_modeler.py
│       │   ├── bertopic_modeler.py
│       │   ├── kmeans_modeler.py
│       │   ├── no_topic_modeler.py
│       │   └── topic_modeler_factory.py
│       │
│       └── vectorstores/        # Vector store adapters
│           ├── base_vector_store.py
│           ├── vector_store_adapter.py  # Factory pattern
│           ├── aws_managed_postgres_vector_adapter.py  # AWS RDS + pgvector
│           ├── postgres_vector_adapter.py  # Local PostgreSQL + pgvector
│           └── milvus_vector_adapter.py    # Milvus (future)
│
├── tests/                        # Test suite
│   ├── __init__.py
│   └── test_*.py                # Unit and integration tests
│
├── setup_database/               # Database setup scripts
│   ├── create_tables.sql
│   └── seed_data.sql
│
└── bruno-collection/             # API test collection
    ├── 1. Health Check.bru
    ├── 2. Create Ingestion - New Document.bru
    ├── 3. Get Ingestion Status.bru
    ├── 4. Retrieve Documents - Similarity Search.bru
    └── environments/
        └── Local.bru            # Environment variables
```

---

## Key Changes from Version 1.x

### Major Updates

1. ✅ **Removed GET /v1/ingestions/{id}/versions endpoint** - Not needed for
   current use cases
2. ✅ **Authorization header made optional** - Future provisioned for JWT/OAuth
3. ✅ **Added optional tracking headers** - `x-productCaller`, `x-transactionId`
4. ✅ **Fixed Docker Compose** - Now uses AWS RDS instead of local PostgreSQL
5. ✅ **Source ID as Form field** - Changed from Header to support optional
   multipart data
6. ✅ **Vector similarity with TEXT casting** - Fixed `::vector` cast for
   pgvector operations
7. ✅ **Environment-based vector store** - Uses `VECTOR_STORE_TYPE` env var
8. ✅ **Dynamic chunking strategy** - Uses tenant config instead of hardcoded
   values
9. ✅ **Reorganized adapters to core layer** - Moved `adapters/` to
   `core/vectorstores/` for better organization
10. ✅ **Moved to src/ directory structure** - All source code now under `src/`
    with proper package structure

### Architecture Improvements

- **Src Directory Structure**: All application code organized under `src/`
  directory
- **Core Layer Consolidation**: All core components (chunkers, parsers, topic
  modelers, vectorstores) under `src/core/`
- **Factory Pattern**: VectorStoreFactory in
  `src.core.vectorstores.vector_store_adapter`
- **Consistent Import Paths**:
  `from src.core.vectorstores.vector_store_adapter import VectorStoreFactory`
- **Proper Package Structure**: `tests/`, `setup_database/`, `bruno-collection/`
  at root level alongside `src/`
- **PYTHONPATH Configuration**: Set to project root for clean imports

### Bug Fixes

- Fixed corrupted docstring in app.py
- Fixed Bruno collection environment variables (BASE_URL uppercase)
- Fixed pgvector operator error with proper type casting
- Fixed database connection to target database
- Fixed missing authorization header causing 401 errors

---

## Support & Contact

- **Documentation**: See `REFACTORING_SUMMARY.md` for refactoring details
- **API Spec**: See `openapi.yaml` for complete API documentation
- **Issues**: Check Troubleshooting section above

---

## License

Proprietary - Enterprise Memory Team

---

**Last Updated:** January 20, 2026  
**Version:** 2.0.0