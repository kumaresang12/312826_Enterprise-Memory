# LiteLLM and Bedrock Integration Attempt for MEM-3081

## 🚨 CRITICAL LIMITATION: Mem0 Does NOT Support LiteLLM or Bedrock

**⚠️ See [MEM0_LIMITATIONS.md](MEM0_LIMITATIONS.md) for full details.**

### What We Discovered

After multiple implementation attempts, we discovered that **Mem0 library does NOT support**:
- ❌ `litellm` provider (despite main project using it)
- ❌ `bedrock` provider (despite appearing in some docs)

### What Actually Works

**✅ Final Solution: HuggingFace Embeddings**

```python
config = {
    "embedder": {
        "provider": "huggingface",  # ONLY free option that works
        "config": {
            "model": "BAAI/bge-small-en-v1.5"  # 768 dimensions
        }
    }
}
```

**Why This Matters**:
- ❌ Cannot use same models as main project (Bedrock Cohere)
- ❌ Benchmark is architectural comparison ONLY, not model comparison
- ✅ HuggingFace is free and runs locally
- ✅ Still valid for comparing graph vs vector architectures

---

## Failed Attempts (For Documentation)

### Attempt 1: LiteLLM ❌

```python
# DOES NOT WORK
config = {
    "embedder": {
        "provider": "litellm",
        "config": {"model": "bedrock/cohere.embed-multilingual-v3"}
    }
}
```
**Error**: `Unsupported embedding provider: litellm`

### Attempt 2: AWS Bedrock Direct ❌

```python
# DOES NOT WORK (despite docs suggesting it does)
config = {
    "embedder": {
        "provider": "bedrock",
        "config": {
            "model": "cohere.embed-multilingual-v3",
            "aws_access_key_id": "...",
            "aws_secret_access_key": "...",
            "aws_region": "us-east-1"
        }
    }
}
```
**Error**: `Unsupported embedding provider: bedrock`

---

## Actual Supported Providers in Mem0 (Confirmed)

### For Embeddings:
- ✅ `openai` - OpenAI API (costs money)
- ✅ `huggingface` - HuggingFace models (free, local)
- ✅ `ollama` - Local Ollama (free, local)
- ❌ `bedrock` - **NOT SUPPORTED** (despite appearing in docs)
- ❌ `litellm` - **NOT SUPPORTED**
- ❌ `cohere` - Untested (likely requires API key)
- ❌ `vertex` - Untested

### For LLM (memory extraction - not needed in this spike):
- ✅ `openai` - OpenAI API
- ❌ `huggingface` - **NOT SUPPORTED**
- ❌ `bedrock` - **NOT SUPPORTED**
- ❌ `litellm` - **NOT SUPPORTED**

---

## Impact on MEM-3081 Spike

### ❌ What We Cannot Do:
- Use same models as main project (Bedrock Cohere embeddings)
- Use LiteLLM proxy for centralized access
- Perform direct model-to-model performance comparison
- Test production-identical embedding quality

### ✅ What We Can Still Do:
- Compare **architectural approaches**: Graph (Neo4j) vs Vector (Milvus)
- Demonstrate semantic search patterns with Mem0
- Use free local embeddings (HuggingFace)
- Validate that both approaches work technically

### 📊 Benchmark Validity

| Comparison Type | Valid? | Notes |
|-----------------|--------|-------|
| **Architecture** | ✅ Yes | Neo4j graph vs Milvus vector comparison valid |
| **Query Patterns** | ✅ Yes | Relationship traversal vs semantic search valid |
| **Model Performance** | ❌ No | Different models (BGE vs Cohere) |
| **Production Parity** | ❌ No | HuggingFace ≠ Bedrock |

**Conclusion**: This spike provides **architectural insights** but cannot claim **production model parity**.

---

## Current Working Configuration

### .env File
```bash
# HuggingFace (only free option that works)
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
MILVUS_COLLECTION=mem3081_context_frames
MILVUS_DIM=768  # BGE model dimensions (NOT 1024)

# Milvus (shared with main project)
MILVUS_URL=http://localhost:19530

# Neo4j (local docker-compose)
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=testpassword
```

### Python Configuration
```python
config = {
    "embedder": {
        "provider": "huggingface",
        "config": {
            "model": os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
        }
    },
    "vector_store": {
        "provider": "milvus",
        "config": {
            "collection_name": os.getenv("MILVUS_COLLECTION"),
            "url": os.getenv("MILVUS_URL"),
            "embedding_model_dims": 768  # MUST match model
        }
    }
}
```

### Dependencies
```txt
# Core
mem0ai>=0.1.0
pymilvus>=2.3.7
sentence-transformers>=2.2.0  # Required for HuggingFace embeddings

# NOT needed anymore
# boto3>=1.26.0  # Was for Bedrock, not supported
```

---

## What Changed From Original Plan

### Original Goal
- ✅ Use LiteLLM proxy
- ✅ Use Bedrock Cohere embeddings
- ✅ Match main project exactly

### What Actually Happened
- ❌ Mem0 doesn't support LiteLLM
- ❌ Mem0 doesn't support Bedrock (despite docs)
- ⚠️ Used HuggingFace as only free alternative

### Lesson Learned
**Always validate library provider support BEFORE architecting**. Documentation can be misleading or outdated.

---

## Recommendations for Future Work

### If You Need Production Parity:
1. **Skip Mem0 library entirely**
2. **Use direct integration**:
   - Call LiteLLM API directly for embeddings
   - Store vectors in Milvus manually
   - Query Milvus directly for search
3. **Use different library**:
   - LangChain (flexible provider support)
   - LlamaIndex (supports custom embeddings)
   - Direct Milvus + LiteLLM

### If You Want to Use Mem0:
1. **Pay for OpenAI** (only production-grade option)
2. **Accept HuggingFace** for free testing
3. **Run Ollama locally** for privacy-focused setup

---

## References

- [MEM0_LIMITATIONS.md](MEM0_LIMITATIONS.md) - Full limitation documentation
- [Mem0 Docs](https://docs.mem0.ai/) - Official documentation
- [Mem0 GitHub](https://github.com/mem0ai/mem0) - Source code & issues
- [SPIKE_REPORT.md](SPIKE_REPORT.md) - Comprehensive spike findings
- Our failed attempts - Multiple iterations documented in this file

---

## \u2705 Final Outcome (April 15, 2026)

### What We Actually Implemented

After discovering Mem0's limitations, we **bypassed the Mem0 library entirely**:

```python
# Final working implementation (NO Mem0 library)
from pymilvus import MilvusClient
from sentence_transformers import SentenceTransformer

embedding_model = SentenceTransformer("BAAI/bge-small-en-v1.5")  # 384 dims
milvus_client = MilvusClient(uri="http://localhost:19530")

# Direct vector storage without Mem0 wrapper
embedding = embedding_model.encode(text).tolist()
milvus_client.insert(collection_name="mem3081", data=[{
    "vector": embedding,
    "text": text
}])
```

### Why This Is Better

**Compared to Mem0 library**:
- \u2705 No OpenAI API key required
- \u2705 No external dependencies
- \u2705 100% free and local
- \u2705 Simpler code (no Mem0 abstraction layer)
- \u2705 Full control over embeddings
- \u274c Manual embedding generation (but that's acceptable)

### Benchmark Success

**Final Results**:
- \u2705 Neo4j: 33.56 ms average (structured queries)
- \u2705 Milvus + HuggingFace: 462 ms average (semantic search)
- \u2705 Both systems working and validated
- \u2705 Clear architectural guidance provided

### Lessons for Future Work

1. **Don't use Mem0 library** for Enterprise Memory project
   - Too many provider limitations
   - Requires OpenAI (cost + external dependency)
   - Doesn't support Bedrock/LiteLLM

2. **Direct Milvus integration is preferred**
   - Use SentenceTransformers for embeddings
   - Use pymilvus for vector storage
   - Simpler and more flexible

3. **LiteLLM can still be used** for embeddings
   - Call LiteLLM API directly 
   - Don't rely on library wrappers
   - Integrate at application level

---

**Status**: Original goal of using LiteLLM via Mem0 = \u274c FAILED  
**Status**: Alternative solution (direct Milvus) = \u2705 SUCCESS  
**Recommendation**: Use direct Milvus + SentenceTransformer for semantic search
