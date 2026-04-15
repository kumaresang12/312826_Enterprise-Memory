# MEM-3081: Critical Limitation Documentation

## \ud83d\udea8 CRITICAL FINDING: Mem0 Provider Limitations

### What We Discovered

During implementation of MEM-3081, we discovered that **Mem0 library has severe provider limitations** that prevent using the same models as the main project.

### Attempted Configurations (All Failed)

#### Attempt 1: LiteLLM Proxy (\u274c FAILED)
```python
config = {
    "embedder": {
        "provider": "litellm",  # NOT SUPPORTED
        "config": {...}
    }
}
```
**Error**: `Unsupported embedding provider: litellm`

#### Attempt 2: AWS Bedrock Direct (\u274c FAILED)
```python
config = {
    "embedder": {
        "provider": "bedrock",  # WRONG NAME - should be "aws_bedrock"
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

**\ud83d\udd0d Discovery**: Checked [Mem0 source code (factory.py)](https://github.com/mem0ai/mem0/blob/main/mem0/utils/factory.py#L156-L167) - the correct provider name is `aws_bedrock`, not `bedrock`. However, even with the correct name, Mem0 still required OpenAI API key for LLM operations.

#### Attempt 3: HuggingFace LLM (\u274c FAILED) 
```python
config = {
    "llm": {
        "provider": "huggingface",  # NOT SUPPORTED for LLM
        "config": {"model": "meta-llama/Llama-3.2-1B-Instruct"}
    }
}
```
**Error**: `Unsupported LLM provider: huggingface`

### \u2705 Working Configuration

**Configuration that actually works:**

```python
config = {
    "version": "v1.1",  # Important: Use v1.1 for vector-only mode
    "embedder": {
        "provider": "huggingface",  # WORKS for embeddings
        "config": {"model": "BAAI/bge-small-en-v1.5"}
    },
    "vector_store": {
        "provider": "milvus",
        "config": {
            "collection_name": "context_frames_3081_mem0",
            "url": "http://localhost:19530",
            "embedding_model_dims": 768
        }
    }
    # NO LLM config - not needed for search
}
```

**Required workaround in .env:**
```bash
# Dummy OpenAI key (not used but required by Mem0 initialization check)
OPENAI_API_KEY=sk-dummy-key-for-mem0-init-not-actually-used
```

**Why this works:**
- `version: "v1.1"` enables simpler vector-only operations
- Dummy OPENAI_API_KEY satisfies Mem0's initialization check
- No actual OpenAI calls are made (we use HuggingFace embeddings)
- No LLM provider needed for basic vector search

---

## Mem0 Supported Providers (Verified from Official Sources)

**\ud83d\udd0d Official Sources**:
- [Mem0 GitHub - factory.py](https://github.com/mem0ai/mem0/blob/main/mem0/utils/factory.py) (source code)
- [Mem0 Documentation - Embedders](https://docs.mem0.ai/components/embedders/overview)
- [Mem0 Documentation - AWS Bedrock](https://docs.mem0.ai/components/embedders/models/aws_bedrock)

### Embeddings (EmbedderFactory):
**Confirmed supported providers** from [factory.py lines 156-167](https://github.com/mem0ai/mem0/blob/main/mem0/utils/factory.py#L156-L167):
- \u2705 `openai` - OpenAI API (requires API key, costs money)
- \u2705 `azure_openai` - Azure Open AI
- \u2705 `huggingface` - HuggingFace models (free, runs locally)
- \u2705 `ollama` - Local Ollama (free, runs locally)
- \u2705 `gemini` - Google Gemini AI
- \u2705 `vertexai` - Google Vertex AI
- \u2705 `together` - Together AI
- \u2705 `lmstudio` - LM Studio
- \u2705 `langchain` - LangChain embeddings
- \u2705 `aws_bedrock` - **AWS Bedrock IS supported** ([docs](https://docs.mem0.ai/components/embedders/models/aws_bedrock))
- \u2705 `fastembed` - FastEmbed
- \u274c `litellm` - **NOT in embedder factory** (only for LLMs)
- \u274c `bedrock` - **Invalid name** (use `aws_bedrock`)

### LLM (for memory extraction - LlmFactory):
**Confirmed supported providers** from [factory.py lines 27-47](https://github.com/mem0ai/mem0/blob/main/mem0/utils/factory.py#L27-L47):
- \u2705 `openai` - OpenAI API
- \u2705 `anthropic` - Anthropic Claude
- \u2705 `gemini` - Google Gemini
- \u2705 `aws_bedrock` - AWS Bedrock LLMs
- \u2705 `litellm` - **LiteLLM IS supported for LLMs** (just not embeddings!)
- \u2705 `ollama` - Local Ollama
- \u2705 `azure_openai` - Azure OpenAI
- \u2705 `groq`, `together`, `deepseek`, `minimax`, `xai`, etc.
- \u274c `huggingface` - **NOT in LLM factory** (only for embeddings)

### \ud83d\udcdd Key Clarifications

1. **AWS Bedrock IS supported** but with the provider name `aws_bedrock` (not `bedrock`)
   - See [official documentation](https://docs.mem0.ai/components/embedders/models/aws_bedrock)
   - Supports models: `amazon.titan-embed-text-v1`, `amazon.titan-embed-text-v2:0`
   - **BUT**: Only supports Amazon Titan models, not Cohere embeddings on Bedrock

2. **LiteLLM is supported for LLMs** but NOT for embeddings
   - You can use `litellm` as an LLM provider for memory extraction
   - But you cannot use `litellm` as an embedder provider
   - This is why our attempt to use LiteLLM for embeddings failed

3. **The real limitation we hit**:
   - We wanted `cohere.embed-multilingual-v3` via Bedrock
   - Mem0's `aws_bedrock` embedder only supports Amazon Titan models
   - Cohere models on Bedrock are not accessible through Mem0
   - Even if embeddings worked, Mem0 still needed an LLM (defaulted to OpenAI)

---

## Impact on MEM-3081 Spike

### What This Actually Means:

1. **\u274c Cannot use Bedrock Cohere embeddings** (Mem0 Bedrock only supports Titan)
2. **\u274c Cannot use LiteLLM for embeddings** (not in embedder factory)
3. **\u26a0\ufe0f Could have used Bedrock Titan** (but decided not to for consistency with main project)
4. **\u2705 Used HuggingFace** (only free option that doesn't require API keys)
5. **\ud83d\udea7 Comparison is architectural, not model-based**

### Benchmark Validity:

| Aspect | Valid? | Notes |
|--------|--------|-------|
| **Architecture Comparison** | \u2705 Yes | Graph vs Vector approach comparison is valid |
| **Model Comparison** | \u274c No | Different embedding models (BGE vs Cohere) |
| **Performance Comparison** | \u26a0\ufe0f Partial | Shows relative performance, but not absolute |
| **Production Readiness** | \u274c No | HuggingFace \u2260 Bedrock Cohere embeddings |

### What Can We Conclude:

\u2705 **Can conclude:**
- Neo4j is better for relationship-based queries
- Mem0+Milvus is better for semantic similarity
- Graph databases excel at lineage tracing
- Vector stores excel at natural language search

\u274c **Cannot conclude:**
- Which specific embedding model performs better
- Exact performance comparison with production setup
- Cost-benefit analysis (using free vs paid models)

---

## Recommendations for Future Spikes

### Option 1: Use OpenAI (If Budget Allows)
```python
config = {
    "embedder": {
        "provider": "openai",
        "config": {
            "model": "text-embedding-3-small",
            "api_key": "sk-..."
        }
    }
}
```
**Pro**: Production-grade embeddings  
**Con**: Costs ~$0.00002 per 1K tokens

### Option 2: Skip Mem0, Use Direct Integration
Instead of Mem0 library:
1. Call LiteLLM API directly for embeddings
2. Store in Milvus manually
3. Query Milvus directly

**Pro**: Can use any model  
**Con**: More code to write

### Option 3: Different Library
Explore alternatives:
- **LangChain**: Supports any embedding via callbacks
- **LlamaIndex**: Flexible provider support
- **Direct Milvus + LiteLLM**: Full control

---

## Lessons Learned

1. **\ud83d\udea8 Always verify library provider support in SOURCE CODE**
   - Documentation may be incomplete or outdated
   - Check the actual factory.py or equivalent to see exact provider names
   - Our mistake: trusted docs, didn't verify source code early enough

2. **\ud83d\udcdd Provider names matter: `bedrock` vs `aws_bedrock`**
   - Official source: `aws_bedrock` is correct ([factory.py](https://github.com/mem0ai/mem0/blob/main/mem0/utils/factory.py#L156-L167))
   - Official docs confirm: [AWS Bedrock page](https://docs.mem0.ai/components/embedders/models/aws_bedrock)
   - Our error: used `bedrock` instead of `aws_bedrock`

3. **\u2699\ufe0f Embedder vs LLM providers are different**
   - Some providers work for embeddings but not LLMs (`huggingface`)
   - Some work for LLMs but not embeddings (`litellm`)
   - Check both factories before assuming support

4. **\ud83d\udd0d Bedrock Cohere embeddings not accessible via Mem0**
   - Mem0's `aws_bedrock` embedder only supports Amazon Titan models
   - Cannot use `cohere.embed-multilingual-v3` through Mem0
   - Would need direct Bedrock SDK or LiteLLM integration

5. **\ud83d\udcca Direct integration can be simpler than library wrappers**
   - Mem0 added complexity we didn't need
   - Direct Milvus + SentenceTransformer was cleaner
   - Focus on architectural insights when model parity isn't possible

6. **\ud83d\udcda Always link to official sources in documentation**
   - GitHub source code is the ultimate truth
   - Links to specific lines prevent future confusion
   - Our docs now include proper references

---

## Final Implementation

**MEM-3081 uses:**
- **Neo4j**: Full functionality with production graph database
- **Mem0 + Milvus + HuggingFace**: Free, works, but different models
- **Comparison**: Valid for architecture, limited for model performance

**Key Takeaway**: This spike successfully demonstrates **architectural differences** between graph-based and vector-based context storage, even though it couldn't achieve model-level parity due to Mem0's provider limitations.

---

## References

### Official Documentation
- [Mem0 Documentation](https://docs.mem0.ai/) - Main documentation site
- [Mem0 Embedders Overview](https://docs.mem0.ai/components/embedders/overview) - List of supported embedders
- [Mem0 AWS Bedrock Page](https://docs.mem0.ai/components/embedders/models/aws_bedrock) - AWS Bedrock embedder documentation

### Official Source Code (GitHub)
- [Mem0 GitHub Repository](https://github.com/mem0ai/mem0) - Main repo
- [factory.py - EmbedderFactory](https://github.com/mem0ai/mem0/blob/main/mem0/utils/factory.py#L156-L167) - **Embedder providers list** (definitive source)
- [factory.py - LlmFactory](https://github.com/mem0ai/mem0/blob/main/mem0/utils/factory.py#L27-L47) - **LLM providers list** (shows litellm IS supported for LLMs)
- [Mem0 GitHub Issues](https://github.com/mem0ai/mem0/issues) - Community issues and discussions

### Related Documentation (This Spike)
- [SPIKE_REPORT.md](./SPIKE_REPORT.md) - Comprehensive spike findings
- [README.md](./README.md) - Spike overview and setup
- [LITELLM_INTEGRATION.md](./LITELLM_INTEGRATION.md) - LiteLLM integration attempts

### Key Findings
- **Provider Name**: Use `aws_bedrock` not `bedrock` (verified in [source code](https://github.com/mem0ai/mem0/blob/main/mem0/utils/factory.py#L165))
- **LiteLLM Support**: Only for LLMs, NOT for embeddings (verified in [factory.py](https://github.com/mem0ai/mem0/blob/main/mem0/utils/factory.py))
- **Cohere on Bedrock**: NOT accessible through Mem0 (only Amazon Titan models supported)
