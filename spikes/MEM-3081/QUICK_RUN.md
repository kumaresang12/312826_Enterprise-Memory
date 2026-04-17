# 🏃 Quick Run Guide for MEM-3081

## Copy-Paste Commands (Ubuntu/WSL Terminal)

### 1️⃣ Start Main Project Services
```bash
cd /mnt/c/312826_Reinvention.AI\ mono\ repo/312826_Enterprise-Memory
docker-compose up -d milvus
docker-compose ps
```

**Expected:** See `milvus` service running

**Note:** LiteLLM is NOT required - Mem0 uses HuggingFace models directly

---

### 2️⃣ Start Spike Neo4j Service
```bash
cd spikes/MEM-3081
docker-compose up -d neo4j
docker-compose ps
```

**Expected:** See `neo4j-mem3081` service running

---

### 3️⃣ Install Python Dependencies

**IMPORTANT**: The `.env` file already includes a dummy OPENAI_API_KEY (not actually used but required by Mem0 initialization).

**Verify .env has this line:**
```bash
OPENAI_API_KEY=sk-dummy-key-for-mem0-init-not-actually-used
```

Then install dependencies:

**Ubuntu/WSL Python:**
```bash
cd /mnt/c/312826_Reinvention.AI\ mono\ repo/312826_Enterprise-Memory/spikes/MEM-3081
pip3 install -r requirements.txt
```

---

### 4️⃣ Run Benchmark

**From same environment as Step 3:**

**Windows Python:**
```powershell
cd "c:\312826_Reinvention.AI mono repo\312826_Enterprise-Memory\spikes\MEM-3081\benchmark"
python benchmark_runner.py
```

**Ubuntu/WSL Python:**
```bash
cd /mnt/c/312826_Reinvention.AI\ mono\ repo/312826_Enterprise-Memory/spikes/MEM-3081/benchmark
python benchmark_runner.py
```

---

## ✅ Verification Commands

### Check Services Are Running
```bash
# Check all containers
docker ps

# Should see: neo4j-mem3081, milvus (litellm not required)
```

### Test Service Connectivity
```bash
# Test Milvus (should return status info)
curl http://localhost:19530/healthz

# Access Neo4j Browser
# Open: http://localhost:7474
# URI: bolt://localhost:7687
# User: neo4j
# Pass: spike3081
```

---

## 🛑 Stop Everything

```bash
# Stop spike services
cd /mnt/c/312826_Reinvention.AI\ mono\ repo/312826_Enterprise-Memory/spikes/MEM-3081
docker-compose down

# Stop main project services (optional)
cd /mnt/c/312826_Reinvention.AI\ mono\ repo/312826_Enterprise-Memory
docker-compose down milvus
```

---

## 🔴 Common Issues

### Port Already in Use
```bash
# Check what's using the port
netstat -ano | findstr :7474   # Neo4j HTTP
netstat -ano | findstr :7687   # Neo4j Bolt
netstat -ano | findstr :19530  # Milvus

# Solution: Stop conflicting service or use different ports
```

### Service Won't Start
```bash
# View logs
docker-compose logs neo4j
docker-compose logs milvus

# Restart
docker-compose restart neo4j
```

### Python Package Issues
```bash
# Upgrade pip first
pip install --upgrade pip

# Reinstall dependencies
pip install -r requirements.txt --force-reinstall
```

---

## 📊 Expected Benchmark Output

```
================================================================================
MEM-3081 SPIKE: NEO4J VS MEM0+MILVUS FOR CONTEXT FRAME STORAGE
================================================================================

🔧 Initializing Neo4j...
✓ Neo4j connection verified

NEO4J DATA LOADER
============================================================
📦 Loading Context Frames into Neo4j...
  ✓ Created Intent: Digital Insurance Transformation
  ✓ Created Workstream: Core Systems Modernization
  ... [15 total nodes]
✓ Loaded 15 ContextFrame nodes

🔗 Loading relationships into Neo4j...
  ✓ Created DECOMPOSES_INTO: intent-1 → ws-1
  ... [20 total relationships]
✓ Loaded 20 relationships

🔧 Initializing Mem0+Milvus with AWS Bedrock...
  Region: us-east-1
  Milvus Collection: context_frames_3081_mem0
✓ Milvus connection validated
✓ Mem0 Memory successfully initialized (Real mode, not mock)
  Embedding: cohere.embed-multilingual-v3 (Bedrock)
  Vector Store: Milvus at http://localhost:19530

MEM0 + MILVUS DATA LOADER
============================================================
📦 Loading Context Frames into Mem0+Milvus...
  ✓ Added 1/15: Digital Insurance Transformation
  ... [15 total memories]
✓ Loaded 15 ContextFrames to Mem0

================================================================================
BENCHMARK RESULTS
================================================================================

────────────────────────────────────────────────────────────────────────────────
Query 1: Find capabilities in Workstream
────────────────────────────────────────────────────────────────────────────────
✓ Neo4j:        45.23 ms | 12 results | [FNOL Automation, Claims Adjudication...]
✓ Mem0+Milvus:  23.15 ms |  5 results | [Context Frame: FNOL Automation...]

  📊 Mem0 is 95% faster

[... more queries ...]

================================================================================
SUMMARY & ANALYSIS
================================================================================

📊 Neo4j Performance:
   Average latency: 42.15 ms
   Queries run: 5
   Strengths: Graph traversal, relationship queries, lineage tracing
   Weakness: No semantic understanding

📊 Mem0+Milvus Performance:
   Average latency: 28.42 ms
   Queries run: 5
   Strengths: Semantic similarity, flexible querying
   Weakness: No relationship understanding

================================================================================
RECOMMENDATIONS
================================================================================
[Detailed recommendations for when to use each approach]
```
