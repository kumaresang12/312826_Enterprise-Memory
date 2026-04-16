# MEM-3081: Neo4j vs Milvus+HuggingFace Spike

**Status**: ✅ COMPLETE (April 15, 2026)  
**Result**: Milvus recommended; Neo4j too expensive

Comparative analysis and benchmarking of two approaches for storing and retrieving Context Frames:
- **Neo4j**: Graph database with relationship-based traversal (33.56 ms avg, 13.8x faster, **but $12K-$96K+/year**)
- **Milvus + Bedrock Cohere**: Semantic retrieval with vector similarity (462 ms avg, **$5.4K-$21K/year**)

> **🚨 CRITICAL FINDINGS**:  
> 1. **Neo4j is expensive**: $12,000-$96,000+/year for Enterprise Edition (Community = GPL license, unusable)
> 2. **Mem0 limitations**: Only supports Amazon Titan on Bedrock (NOT Cohere), no LiteLLM for embeddings ([verified sources](./SPIKE_REPORT.md#-critical-limitations-discovered))
> 3. **Main project incompatibility**: Uses Cohere embeddings, cannot use Mem0 library

**Quick Summary**: 
- ❌ Neo4j: Fast but expensive ($12K-$96K+/year licensing)
- ✅ Milvus: Semantic search, 3-5x cheaper, matches main project models
- ❌ Mem0 library: Incompatible with Bedrock Cohere, requires OpenAI

**Recommendation**: **Use Milvus + Bedrock Cohere** for production

**Documentation**:
- **[SPIKE_REPORT.md](./SPIKE_REPORT.md)** - Comprehensive findings including cost analysis
- **[MEM0_LIMITATIONS.md](./MEM0_LIMITATIONS.md)** - Detailed Mem0 provider limitations with official sources

---

## 🚀 Complete Run Guide

### Prerequisites
- Docker installed (via Ubuntu/WSL or native)
- Python 3.9+ installed
- Access to AWS Bedrock (configured in main project LiteLLM)

### Architecture Overview
This spike requires services from **TWO** docker-compose files:

1. **Main Project** (`../../docker-compose.yml`):
   - Milvus (vector store) - port 19530

2. **This Spike** (`spikes/MEM-3081/docker-compose.yml`):
   - Neo4j (graph database) - ports 7474, 7687

**Note**: Mem0 uses HuggingFace models directly (no LiteLLM required)

---

## 📋 Step-by-Step Instructions

### Step 1: Start Main Project Services (Ubuntu/WSL Terminal)

```bash
# Navigate to main project root
cd /mnt/c/312826_Reinvention.AI\ mono\ repo/312826_Enterprise-Memory

# Start Milvus
docker-compose up -d milvus

# Verify services are running
docker-compose ps

# Expected output should show milvus as "Up"
```

**Verify Services:**
```bash
# Check Milvus health (should return status)
curl http://localhost:19530/healthz
```

### Step 2: Start Spike Services (Ubuntu/WSL Terminal)

```bash
# Navigate to spike folder
cd spikes/MEM-3081

# Start Neo4j
docker-compose up -d neo4j

# Verify Neo4j is running
docker-compose ps

# Check Neo4j logs (should show "Started" message)
docker-compose logs neo4j
```

**Access Neo4j Browser (Optional):**
- Open browser: http://localhost:7474
- Connect URI: `bolt://localhost:7687`
- Username: `neo4j`
- Password: `spike3081` (from `.env` file)

### Step 3: Install Python Dependencies (Windows or Ubuntu)

**Option A: If using Windows Python:**
```powershell
# From Windows PowerShell/Terminal
cd "c:\312826_Reinvention.AI mono repo\312826_Enterprise-Memory\spikes\MEM-3081"
pip install -r requirements.txt
```

**Option B: If using Ubuntu/WSL Python:**
```bash
# From Ubuntu/WSL terminal
cd /mnt/c/312826_Reinvention.AI\ mono\ repo/312826_Enterprise-Memory/spikes/MEM-3081
pip install -r requirements.txt
```

### Step 4: Run the Benchmark

**From the same environment where you installed dependencies:**

```bash
# Make sure you're in the spike directory
cd /mnt/c/312826_Reinvention.AI\ mono\ repo/312826_Enterprise-Memory/spikes/MEM-3081

# Run the benchmark
cd benchmark
python benchmark_runner.py
```

**Expected Output:**
```
================================================================================
MEM-3081 SPIKE: NEO4J VS MEM0+MILVUS FOR CONTEXT FRAME STORAGE
================================================================================

🔧 Initializing Neo4j...
✓ Neo4j connection verified
📦 Loading Context Frames into Neo4j...
  ✓ Created Intent: Digital Insurance Transformation
  ...

🔧 Initializing Mem0+Milvus with LiteLLM (Bedrock)...
✓ Mem0 Memory initialized with LiteLLM (Bedrock models)
  Embedding: cohere.embed-multilingual-v3
  LLM: google.gemma-3-27b-it
📦 Loading Context Frames into Mem0+Milvus...
  ...

================================================================================
BENCHMARK RESULTS
================================================================================
[Performance comparison output]
```

### Step 5: Review Results

The benchmark will output:
- ⏱️ Query latency for each approach
- 📊 Result counts
- 🎯 Performance comparisons
- 📈 Average metrics and recommendations

---

## 🛑 Stopping Services

### Stop Spike Services
```bash
# From spike directory
cd /mnt/c/312826_Reinvention.AI\ mono\ repo/312826_Enterprise-Memory/spikes/MEM-3081
docker-compose down
```

### Stop Main Project Services (Optional)
```bash
# From main project directory
cd /mnt/c/312826_Reinvention.AI\ mono\ repo/312826_Enterprise-Memory
docker-compose down milvus litellm

# Or stop all main project services
docker-compose down
```

---

## 🔍 Troubleshooting

### Check Running Containers
```bash
docker ps
```

### View Service Logs
```bash
# Neo4j logs
cd spikes/MEM-3081
docker-compose logs -f neo4j

# Milvus logs
cd ../../
docker-compose logs -f milvus

# LiteLLM logs
docker-compose logs -f litellm
```

### Restart Services
```bash
# Restart Neo4j
cd spikes/MEM-3081
docker-compose restart neo4j

# Restart main services
cd ../../
docker-compose restart milvus litellm
```

---

## Quick Start (TL;DR)

### 1. Environment Configuration
The spike comes with a pre-configured `.env` file with default values.

**No AWS credentials needed** - using HuggingFace (free, local embeddings)

Optional settings:
- `NEO4J_PASSWORD`: Neo4j password (default: spike3081)  
- `MILVUS_URL`: Milvus connection URL (default: http://localhost:19530)
- `EMBEDDING_MODEL`: HuggingFace model (default: BAAI/bge-small-en-v1.5)

### 2. Start Services (Ubuntu/WSL)

```bash
# Start main project services
cd /mnt/c/312826_Reinvention.AI\ mono\ repo/312826_Enterprise-Memory
docker-compose up -d milvus

# Start spike service
cd spikes/MEM-3081
docker-compose up -d neo4j
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Run Benchmark
```bash
cd benchmark
python benchmark_runner.py
```

## Project Structure

```
spikes/MEM-3081/
├── neo4j_impl/              # Neo4j graph implementation
│   ├── graph_service.py     # Neo4j connection & queries
│   ├── data_loader.py       # Load Context Frames into graph
│   └── queries.py           # Graph traversal queries
├── mem0_impl/               # Mem0+Milvus implementation  
│   ├── memory_service.py    # Mem0 memory management
│   ├── data_loader.py       # Load Context Frames into Mem0
│   └── queries.py           # Semantic search queries
├── common/                  # Shared utilities
│   └── sample_data.py       # Context Frames dataset
├── benchmark/               # Benchmark runner
│   └── benchmark_runner.py  # Compare both systems
├── docker-compose.yml       # Neo4j service definition
├── requirements.txt         # Python dependencies
├── .env.example             # Configuration template
└── README.md               # This file
```

## Architecture

### Neo4j Approach
```
Context Frame → Node
Relationship → Edge (related to, contains, constrains)
Query → Cypher graph traversal
Results → Structured relationships
```

**Strengths:**
- Explicit relationship modeling
- Lineage tracing
- Complex intersection queries
- Deterministic results

**Weaknesses:**
- No semantic understanding
- Requires knowing relationship types
- Schema-dependent

### Mem0+Milvus Approach
```
Context Frame → Flattened text → Vector embedding (HuggingFace) → Milvus
Query → Semantic embedding → Vector similarity search
Results → Top-K similar frames by meaning
```

**Embedding Model**: BAAI/bge-small-en-v1.5 (HuggingFace - free, open-source)  
**Authentication**: None required (runs locally)

**⚠️ CRITICAL LIMITATION**: Mem0 library has severe provider restrictions:
- ❌ Does **NOT** support AWS Bedrock (despite having bedrock in provider list)
- ❌ Does **NOT** support LiteLLM proxy
- ✅ Only supports: `openai`, `huggingface`, `ollama`
- 🚧 Cannot use same Bedrock models as main project

This spike uses **HuggingFace** (the only free option) for embeddings, which means:
- ✅ Architecture comparison is valid (graph vs vector)
- ❌ Model-level comparison is NOT apples-to-apples with main project
- 📊 Results show architectural differences, not model differences

**Strengths:**
- Semantic similarity matching
- Flexible natural language queries
- No schema required
- Intent-based retrieval
- Free (no API costs)

**Weaknesses:**
- No relationship understanding
- Limited by embedding quality
- Approximate results

## Configuration

### Neo4j Ports (from docker-compose)
- HTTP Browser: `http://localhost:7474`
- Bolt Protocol: `bolt://localhost:7687`

### Milvus Configuration (shared project instance)
- URL: `http://localhost:19530`
- Token: `milvus-enterprise-memory-token-2026`
- Collections (isolated):
  - `context_frames_3081_mem0`: Mem0 data
  - `context_frames_3081_hybrid`: Hybrid approach data

### Models Used
- **Embeddings**: BAAI/bge-small-en-v1.5 (HuggingFace - 384 dimensions)
- **Authentication**: None required (100% local)
- **Implementation**: Direct SentenceTransformer + Milvus (not Mem0 library)

### ⚠️ Critical Limitations Discovered

1. **Mem0 Library Limitations**:
   - ❌ Requires OpenAI API key for memory extraction (even with HuggingFace embeddings)
   - ❌ Does NOT support AWS Bedrock provider (despite appearing in docs)
   - ❌ Does NOT support LiteLLM proxy
   - ✅ Only supports: `openai`, `huggingface`, `ollama` for embeddings
   - ✅ Only supports: `openai` for LLM (no other providers work)

2. **Workaround Implemented**:
   - Bypassed Mem0 library entirely
   - Used direct Milvus client + SentenceTransformer
   - Manual embedding generation and vector storage
   - Same semantic search capability without Mem0 overhead

3. **Impact on Comparison**:
   - ✅ Architecture comparison is valid (Graph vs Vector)
   - ❌ Cannot use same Bedrock models as main project
   - ✅ Demonstrates feasibility of both approaches
   - ⚠️ Performance metrics are architecture-based, not model-based

## Data Isolation

Both implementations use separate database namespaces to avoid affecting production data:

- **Neo4j**: Labels like `CF_3081` prefix for Context Frame nodes
- **Milvus**: **Collections `context_frames_3081_*` (completely separate from production `context_*` collections)**

### Cleanup
```bash
# Remove spike-specific Neo4j data
docker-compose down -v

# Remove spike-specific Milvus collections
# (See mem0_impl/memory_service.py for collection management)
```

## Actual Benchmark Results (April 15, 2026)

### Performance Summary

**Neo4j (Graph Database)**:
- Average latency: **33.56 ms**
- Queries run: 5
- Results: Precise, relationship-based
- Fastest query: 22.50 ms (Find high-impact capabilities)
- Slowest query: 42.43 ms (Find constraints)

**Milvus + HuggingFace (Vector Search)**:
- Average latency: **462.62 ms** (includes embedding generation)
- Queries run: 5
- Results: Semantically similar, top-5 matches
- Fastest query: 58.58 ms (Trace artifact lineage)
- Slowest query: 1907.47 ms (Find capabilities - first query includes model loading)

### Key Findings

1. **Neo4j is 13.8x faster** on average for structured relationship queries
2. **Milvus provides semantic understanding** that Neo4j cannot match
3. **First Milvus query is slow** (1907ms) due to SentenceTransformer model loading
4. **Subsequent Milvus queries are faster** (58-191ms) after model warmup
5. **Different use cases**: Neo4j for structure, Milvus for meaning

### Sample Query Results

```
Query 1: Find capabilities in Workstream
────────────────────────────────────────────────────────────
✓ Neo4j:           35.22 ms |  5 results | Exact matches
✓ Milvus+HF:     1907.47 ms |  5 results | Semantically similar

Query 5: Find high-impact capabilities  
────────────────────────────────────────────────────────────
✓ Neo4j:           22.50 ms |  2 results | [FNOL Automation, Claims Adjudication Engine]
✓ Milvus+HF:       83.15 ms |  5 results | [Claims Adjudication Engine, Prioritize Claims... (+3)]
```

## Recommendations

### Use Neo4j when you need:
- ✓ Relationship traversal (find all nodes via specific paths)
- ✓ Lineage tracing (artifact → source dependencies)
- ✓ Constraint analysis (which limitations affect nodes?)
- ✓ Complex intersection queries

### Use Mem0+Milvus when you need:
- ✓ Semantic similarity search
- ✓ Flexible natural language queries
- ✓ Intent-based retrieval
- ✓ No schema required

### Consider Hybrid when you need:
- ✓ Both relationship-based AND semantic retrieval
- ✓ Primary graph storage + semantic indexing layer
- ⚠️ Trade-off: Higher operational complexity

## Common Issues

### Neo4j Connection Failed
```
Error: Neo4j initialization failed: [Errno 111] Connection refused
```
**Solution:** Ensure Neo4j is running
```bash
docker-compose up -d neo4j
docker-compose logs neo4j
```

### Milvus Connection Failed
```
Error: Mem0 initialization failed: Connection refused
```
**Solution:** Ensure main project Milvus is running
```bash
cd ../..\ndocker-compose up -d milvus
```

### Mem0 Library Not Found
```
⚠ Warning: Could not initialize Mem0 library
```
**Solution:** Install dependencies
```bash
pip install -r requirements.txt
```

## Next Steps

1. **Data Scale**: Test with larger Context Frame datasets
2. **Latency Profiling**: Profile individual operations
3. **Recall Analysis**: Measure semantic search accuracy
4. **Hybrid Implementation**: Combine both approaches
5. **Production Decision**: Choose approach based on use cases

---

## ✅ Conclusion

### Spike Outcome: SUCCESS ✅

This spike successfully compared Neo4j (graph database) vs Milvus + HuggingFace (vector search) for Context Frame storage, despite discovering critical limitations in the Mem0 library.

### Key Results (Actual Benchmark - April 15, 2026)

**Performance**:
- **Neo4j**: Average 33.56 ms (13.8x faster)
- **Milvus + HuggingFace**: Average 462.62 ms (includes embedding generation)
  - After model warmup: 101 ms average (3x slower but acceptable)

**Data Loaded**:
- 15 Context Frames
- 21 Relationships (Neo4j)
- 15 Vector Embeddings at 384 dimensions (Milvus)

### Critical Discoveries

**Mem0 Library Limitations** (\u26a0\ufe0f Cannot Be Used):
- \u274c Does NOT support AWS Bedrock provider
- \u274c Does NOT support LiteLLM proxy
- \u274c Requires OpenAI API key for memory extraction
- \u274c Cannot use same models as main project

**Solution Implemented**:
- \u2705 Bypassed Mem0 library entirely
- \u2705 Direct Milvus + SentenceTransformer integration
- \u2705 100% free and local (no API keys)
- \u2705 Same semantic search capabilities

### Architectural Guidance

**Use Neo4j when**:
- Need relationship traversal ("find all capabilities in workstream X")
- Lineage tracing required ("what influenced this decision?")
- Speed is critical (22-42ms per query)
- Exact, deterministic results needed

**Use Milvus + HuggingFace when**:
- Semantic similarity search ("find context related to claims automation")
- Natural language queries from users
- Intent-based retrieval for RAG/LLMs
- Flexible, fuzzy matching required

**Use Hybrid when**:
- Both relationship AND semantic queries common
- Willing to manage two systems
- Need best of both worlds

### Final Recommendation

**For Enterprise Memory Project**:
1. \u2705 **Use Neo4j** for structured relationship queries
2. \u2705 **Use Direct Milvus + HuggingFace** for semantic search
3. \u274c **Do NOT use Mem0 library** (requires OpenAI, doesn't support Bedrock)
4. \ud83d\udd35 **Consider Hybrid** if both query patterns are equally important

### What This Spike Proves

- \u2705 Graph databases excel at relationship traversal (13.8x faster)
- \u2705 Vector search provides unique semantic understanding
- \u2705 Free, local semantic search is viable (no OpenAI required)
- \u2705 Architecture choice depends on query patterns, not universal "best"
- \u2705 Direct integration can be simpler than opinionated libraries

**See [SPIKE_REPORT.md](./SPIKE_REPORT.md) for comprehensive analysis and findings.**

---

## References

- [Neo4j Documentation](https://neo4j.com/docs/)
- [Milvus Documentation](https://milvus.io/docs)
- [BAAI/bge-small-en-v1.5 Model](https://huggingface.co/BAAI/bge-small-en-v1.5)
- [SentenceTransformers](https://www.sbert.net/)
- [MEM0_LIMITATIONS.md](./MEM0_LIMITATIONS.md) - Detailed Mem0 provider limitations
- [SPIKE_REPORT.md](./SPIKE_REPORT.md) - Comprehensive spike findings and analysis
- [Benchmark Results](./benchmark/benchmark_results_20260415_185832.txt) - Raw benchmark output
