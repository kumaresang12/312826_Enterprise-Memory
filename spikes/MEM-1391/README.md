# Multimodal Image Embedding & Retrieval Spike

## Overview

This spike evaluates three different approaches for image embedding and
retrieval to determine the optimal strategy for multimodal search capabilities.
The system uses FastAPI, Milvus vector database, Tesseract OCR, and Cohere
embedding models.

## Architecture

### Components

- **FastAPI**: REST API framework
- **Milvus v2.6.9**: Vector database with native multi-vector search
- **Tesseract OCR**: Text extraction from images
- **Cohere Models**:
  - `embed-v4:0` - Multimodal embeddings (1536 dimensions)
  - `embed-multilingual-v3` - Text embeddings (1024 dimensions)
- **LiteLLM Proxy**: Unified API for embedding models

### Folder Structure

```
src/
├── app.py                           # FastAPI application
├── configuration/
│   └── config.py                    # Configuration constants
├── schema/
│   └── models.py                    # Pydantic request/response models
└── services/
    ├── embedding_pipeline_service.py    # Embedding business logic
    ├── retrieval_service.py             # Retrieval business logic
    ├── milvus_service.py                # Milvus operations
    ├── multimodal_embedding_service.py  # Cohere multimodal embeddings
    ├── text_embedding_service.py        # Cohere text embeddings
    └── ocr_service.py                   # Tesseract OCR operations
```

## Three Approaches

### Option A: Multimodal Embeddings

**Collection**: `multimodal_images`

**How it works:**

1. Image is converted to base64
2. Sent to Cohere `embed-v4:0` for embedding generation
3. Single vector (1536 dimensions) stored in Milvus
4. Retrieval uses image query to generate embedding and search

**Advantages:**

- Simple, direct approach
- Captures visual features effectively
- Good for visually similar image search

**Use Case**: Finding images that look similar to the query image

---

### Option B: OCR + Text Embeddings

**Collection**: `ocr_text_embeddings`

**How it works:**

1. Tesseract OCR extracts text from image
2. Extracted text is chunked (200 characters, 50 overlap)
3. Each chunk is embedded using Cohere `embed-multilingual-v3`
4. Multiple vectors (1024 dimensions each) stored with chunk metadata
5. Retrieval uses text query to search against OCR-extracted content

**Advantages:**

- Better for text-heavy images (documents, screenshots, forms)
- Enables semantic text search
- Chunking provides granular retrieval

**Use Case**: Finding images containing specific text or information

---

### Option C: Hybrid Strategy (Recommended)

**Collection**: `hybrid_embedding`

**How it works:**

1. **Dual-Vector Storage**:
   - Generates multimodal embedding (1536d) from image
   - Extracts text via OCR and generates text embedding (1024d)
   - Both vectors stored as separate fields in same collection
2. **Flexible Retrieval**:
   - Supports image-only queries (multimodal search)
   - Supports text-only queries (text search)
   - Supports image + text queries (hybrid search)
3. **Weighted Ranking**:
   - Uses Milvus native multi-vector search
   - WeightedRanker combines results (default: 60% multimodal, 40% text)

**Advantages:**

- Best of both approaches
- Flexible query methods
- Superior accuracy for complex searches
- Native Milvus multi-vector support (efficient)

**Use Case**: General-purpose image search with maximum flexibility

---

## Retrieval Mechanism

### Option A Retrieval

```
Query Image → Base64 → Multimodal Embedding → Vector Search → Results
```

### Option B Retrieval

```
Query Text → Text Embedding → Vector Search → Results (with OCR content)
```

### Option C Retrieval

```
Scenario 1 (Image Query):
Query Image → Multimodal Embedding → Hybrid Search → Weighted Results

Scenario 2 (Text Query):
Query Text → Text Embedding → Hybrid Search → Weighted Results

Scenario 3 (Image + Text Query):
Query Image → Multimodal Embedding
Query Text → Text Embedding
Both Embeddings → Hybrid Search → Weighted Results
```

### Milvus Hybrid Search

Option C uses Milvus native `hybrid_search()` with:

- `AnnSearchRequest` for each vector field
- `WeightedRanker` to combine scores
- Configurable weights (currently 0.6 multimodal, 0.4 text)

---

## API Endpoints

### 1. Health Check

```
GET /
```

Returns system information and available collections.

### 2. Embed Image

```
POST /embed-image
```

**Parameters:**

- `option` (string): "A", "B", or "C"
- `file` (file): Image file to embed

**Response:**

```json
{
  "embedding_dimension": 1536,
  "image_name": "example.jpg",
  "success": true,
  "message": "Successfully embedded image",
  "option_used": "A",
  "extracted_text": "...", // Option B & C only
  "chunk_count": 5 // Option B only
}
```

### 3. Retrieve

```
POST /retrieve
```

**Parameters:**

- `option` (string): "A", "B", or "C"
- `file` (file, optional): Query image (required for Option A & C with image)
- `query_text` (string, optional): Query text (required for Option B, optional
  for C)
- `top_k` (int, default=5): Number of results to return

**Response:**

```json
{
  "option_used": "C",
  "message": "Successfully retrieved results",
  "results": [
    {
      "id": "123456789",
      "distance": 0.85,
      "image_name": "document.jpg",
      "content_type": "image/jpeg",
      "extracted_text": "..."
    }
  ]
}
```

---

## Setup & Running

### Prerequisites

- Docker and Docker Compose
- `.env` file with configuration (see `.env.example`)

### Environment Variables

```env
# Milvus Configuration
MILVUS_URI=http://milvus-standalone:19530
MILVUS_DB_NAME=default

# LiteLLM Configuration
LITELLM_PROXY_URL=http://litellm:4000

# Embedding Models
MULTIMODAL_MODEL=cohere/embed-v4:0
TEXT_MODEL=cohere/embed-multilingual-v3
```

### Start Services

```bash
# Start all services (Milvus, LiteLLM, App)
docker-compose up -d

# View logs
docker-compose logs -f app

# Check health
curl http://localhost:8001
```

### Stop Services

```bash
docker-compose down

# Remove volumes (clears database)
docker-compose down -v
```

---

## Testing

### Test Option A (Multimodal)

```bash
# Embed image
curl -X POST "http://localhost:8001/embed-image" \
  -F "option=A" \
  -F "file=@test_image.jpg"

# Retrieve similar images
curl -X POST "http://localhost:8001/retrieve" \
  -F "option=A" \
  -F "file=@query_image.jpg" \
  -F "top_k=5"
```

### Test Option B (OCR + Text)

```bash
# Embed image with OCR
curl -X POST "http://localhost:8001/embed-image" \
  -F "option=B" \
  -F "file=@document.jpg"

# Retrieve by text query
curl -X POST "http://localhost:8001/retrieve" \
  -F "option=B" \
  -F "query_text=invoice total amount" \
  -F "top_k=5"
```

### Test Option C (Hybrid)

```bash
# Embed image with hybrid approach
curl -X POST "http://localhost:8001/embed-image" \
  -F "option=C" \
  -F "file=@image.jpg"

# Retrieve with text only
curl -X POST "http://localhost:8001/retrieve" \
  -F "option=C" \
  -F "query_text=product specifications" \
  -F "top_k=5"

# Retrieve with image only
curl -X POST "http://localhost:8001/retrieve" \
  -F "option=C" \
  -F "file=@query.jpg" \
  -F "top_k=5"

# Retrieve with both image and text (maximum accuracy)
curl -X POST "http://localhost:8001/retrieve" \
  -F "option=C" \
  -F "file=@query.jpg" \
  -F "query_text=blue color product" \
  -F "top_k=5"
```

---

## Technical Details

### Text Chunking (Option B)

- **Chunk Size**: 200 characters
- **Overlap**: 50 characters
- **Purpose**: Creates more focused embeddings for better retrieval granularity

### Vector Indexing

- **Algorithm**: HNSW (Hierarchical Navigable Small World)
- **Parameters**:
  - M: 16
  - efConstruction: 256
- **Metric**: IP (Inner Product)

### Collection Schemas

**Option A:**

```
- id (primary key)
- vector (1536 dims)
- image_name
- content_type
```

**Option B:**

```
- id (primary key)
- vector (1024 dims)
- image_name
- content_type
- extracted_text
- chunk_index
- total_chunks
```

**Option C:**

```
- id (primary key)
- multimodal_vector (1536 dims)
- text_vector (1024 dims)
- image_name
- content_type
- extracted_text
```

---

## Future Enhancements

### Planned Features

1. **Image URL Storage**
   - Store original image URLs or storage paths
   - Return clickable URLs in retrieval results
   - Enable direct image preview in UI

2. **Metadata Enrichment**
   - Image dimensions, format, file size
   - Upload timestamp
   - User/tenant information
   - Custom tags and categories

3. **Advanced Filtering**
   - Filter by content type
   - Filter by date range
   - Filter by custom metadata fields

4. **Batch Operations**
   - Batch embedding endpoint
   - Batch retrieval endpoint
   - Asynchronous processing for large batches

5. **Weight Tuning**
   - Configurable weights per query
   - Dynamic weight adjustment based on query type
   - A/B testing for optimal weight combinations

6. **Performance Optimization**
   - Redis caching for frequent queries
   - Embedding result caching
   - Pagination for large result sets

7. **Analytics**
   - Search quality metrics
   - Query performance tracking
   - Approach comparison dashboard

### Implementation Note: Image URLs for Hybrid Approach

For production deployment, the hybrid approach should include:

```python
# Enhanced schema
entity = {
    "multimodal_vector": multimodal_embedding,
    "text_vector": text_embedding,
    "image_name": file.filename,
    "image_url": image_storage_url,  # Future: CDN or storage URL
    "content_type": file.content_type,
    "extracted_text": extracted_text,
    "upload_timestamp": datetime.utcnow()
}
```

**Benefits:**

- Direct access to original images
- Faster UI rendering
- CDN integration for performance
- External storage support (S3, Azure Blob, etc.)

---

## Evaluation & Recommendations

### When to Use Each Approach

| Scenario                    | Recommended Option | Reason                   |
| --------------------------- | ------------------ | ------------------------ |
| General image search        | **Option C**       | Flexibility and accuracy |
| Visual similarity only      | Option A           | Simplicity and speed     |
| Document/text search        | Option B           | OCR accuracy             |
| Mixed content types         | **Option C**       | Handles all cases        |
| Limited resources           | Option A           | Single embedding model   |
| Need semantic understanding | **Option C**       | Dual semantic search     |

### Performance Considerations

- **Option A**: Fastest embedding (single model call)
- **Option B**: Slower due to OCR + chunking, more storage
- **Option C**: Moderate speed, best accuracy, slightly more storage

### Accuracy Considerations

Based on spike evaluation:

- **Visual similarity**: Option A > Option C > Option B
- **Text content search**: Option B > Option C > Option A
- **Combined search**: **Option C > Option A ≈ Option B**

---

## Troubleshooting

### Milvus Connection Issues

```bash
# Check Milvus health
docker-compose ps milvus-standalone

# Restart Milvus
docker-compose restart milvus-standalone
```

### OCR Not Working

```bash
# Verify Tesseract installation in container
docker-compose exec app tesseract --version
```

### LiteLLM Errors

```bash
# Check LiteLLM logs
docker-compose logs litellm

# Verify API keys in .env
```

### Collection Already Exists Error

```bash
# Drop collections (Warning: deletes all data)
# Use Milvus CLI or API to drop specific collections
```

---

## Conclusion

OCR performs exceptionally well for image embedding, particularly for text-heavy
images such as documents, screenshots, and forms. The hybrid approach (Option C)
provides the most comprehensive solution for retrieving both images and
supported documents, combining the strengths of visual similarity search with
semantic text understanding. (The Hybrid Approach)

For future implementation, the hybrid approach can be enhanced by incorporating
image URLs into the retrieval results. This will enable direct access to the
original images, facilitate UI rendering, and support CDN integration for
improved performance. By storing image URLs alongside the dual-vector
embeddings, the system can provide complete metadata for retrieved items, making
it production-ready for real-world applications.
