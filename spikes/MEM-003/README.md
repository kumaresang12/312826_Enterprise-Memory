# Memory MCP Server

A Model Context Protocol (MCP) server that provides semantic memory storage, retrieval, and lineage tracking with OPA-based access control policies.

## Table of Contents

1. [Quick Start](#quick-start)
2. [Running with Docker](#running-with-docker)
3. [Running the MCP Inspector](#running-the-mcp-inspector)
4. [Tools Overview](#tools-overview)
5. [OPA Policy Filtering](#opa-policy-filtering)
6. [Memory Models Schema](#memory-models-schema)

---

## Quick Start

### Prerequisites

- Docker and Docker Compose (for containerized setup)
- Python 3.11+ (for local setup)
- Node.js 18+ (for MCP Inspector)

### Installation (Local)

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Run the server:
```bash
python main.py
```

The server starts on `http://localhost:2000` by default.

---

## Running with Docker

### Docker Compose (Recommended)

The easiest way to run the MCP server is using Docker Compose:

```bash
docker compose up -d --build
```

This command:
- Builds the Docker image
- Starts the `mcp-server` container
- Exposes the server on port `2000`
- Sets up the required network

**Environment Details:**
- **Port**: 2000 (exposed locally)
- **Container Name**: mcp-server
- **Base Image**: python:3.11-slim
- **Working Directory**: /app
- **Python Unbuffered Output**: Enabled for real-time logs

### Docker Commands

**View logs:**
```bash
docker compose logs -f mcp-server
```

**Stop the server:**
```bash
docker compose down
```

**Rebuild the image:**
```bash
docker compose up -d --build --no-cache
```

**Access container shell:**
```bash
docker compose exec mcp-server bash
```

### Dockerfile Details

The Dockerfile:
- Uses Python 3.11-slim for minimal footprint
- Installs PyTorch CPU version for embeddings
- Installs all dependencies from requirements.txt
- Exposes port 2000
- Runs `python main.py` as the startup command

---

## Running the MCP Inspector

The MCP Inspector is a powerful tool for testing and inspecting MCP server capabilities.

### Start the MCP Inspector

```bash
npx @modelcontextprotocol/inspector node path/to/mcp-server/main.py
```

Or if the server is already running:

```bash
npx @modelcontextprotocol/inspector
```

### Features

- **Tool Testing**: Test each tool interactively with different parameters
- **Request/Response Inspection**: View the full request and response payloads
- **Error Debugging**: See detailed error messages and stack traces
- **Resource Access**: Test the `memory://` resource protocol
- **Live Documentation**: View tool descriptions and parameter schemas

### Example Inspector Tests

**Test memory.store:**
```json
{
  "content": "Q1 2024 Planning Summary",
  "owner": "alice@company.com",
  "user": "alice@company.com",
  "lineage": {
    "source": "meeting_notes",
    "parent_id": null
  },
  "tags": ["planning", "q1"]
}
```

**Test memory.search:**
```json
{
  "query": "planning",
  "user": "alice@company.com",
  "top_k": 5
}
```

---

## Tools Overview

The Memory MCP server provides 4 main tools for memory management:

### 1. **memory.store** - Store a New Memory

Stores a new memory with semantic embedding, lineage tracking, and access control.

**Purpose**: Create permanent records of information with their source and context.

**Parameters:**
- `content` (string, required): The memory content to store
- `owner` (string, required): The owner of the memory (who it belongs to)
- `lineage` (object, required): Lineage information with source and parent reference
  - `source` (string, required): Where the memory came from
  - `parent_id` (string, optional): Reference to parent memory if derived
- `tags` (array, optional): Classification tags for the memory
- `user` (string, required): User making the request (for policy enforcement)

**OPA Policy Checks:**
- ✅ User must match owner (unless admin)
- ✅ Lineage source must be provided
- ✅ Owner and user must be the same for non-admin

**Returns:**
```json
{
  "success": true,
  "memory": {
    "id": "mem-123",
    "content": "...",
    "owner": "alice@company.com",
    "tags": ["planning", "q1"],
    "lineage": {
      "source": "meeting_notes",
      "parent_id": null
    },
    "metadata": {},
    "embeddings": [...]
  },
  "policy_check": "Stored with lineage source: meeting_notes"
}
```

**Example:**
```bash
# Store a memory from meeting notes
memory.store(
  content="Budget allocation for marketing: $500k",
  owner="alice@company.com",
  user="alice@company.com",
  lineage={"source": "meeting_notes", "parent_id": null},
  tags=["budget", "marketing"]
)
```

---

### 2. **memory.get** - Retrieve a Memory by ID

Retrieves a specific memory with access control checks.

**Purpose**: Fetch individual memories by their unique identifier.

**Parameters:**
- `memory_id` (string, required): The unique identifier of the memory
- `user` (string, required): User making the request (for policy enforcement)

**OPA Policy Checks:**
- ✅ User must be the owner of the memory (unless admin)
- ✅ Returns "Access denied" if user doesn't own the memory

**Returns:**
```json
{
  "id": "mem-123",
  "content": "Budget allocation for marketing: $500k",
  "owner": "alice@company.com",
  "tags": ["budget", "marketing"],
  "lineage": {
    "source": "meeting_notes",
    "parent_id": null
  },
  "metadata": {},
  "embeddings": [...]
}
```

**Example:**
```bash
# Retrieve Alice's memory
memory.get(
  memory_id="mem-123",
  user="alice@company.com"
)

# Access denied - different user
memory.get(
  memory_id="mem-123",
  user="bob@company.com"
)
# Returns: {"error": "Access denied: User bob@company.com does not own this memory..."}
```

---

### 3. **memory.search** - Semantic Search with Policy Filtering

Searches memories using semantic similarity and applies OPA policies to filter results.

**Purpose**: Find relevant memories based on semantic meaning while respecting access controls.

**Parameters:**
- `query` (string, required): The search query
- `user` (string, required): User making the request (for policy filtering)
- `top_k` (integer, optional): Maximum number of results (default: 5)

**OPA Policy Checks:**
- ✅ Results are filtered to show only memories owned by the user
- ✅ Similarity scores are calculated for all results
- ✅ Response includes statistics on how many results were filtered

**Returns:**
```json
{
  "results": [
    {
      "id": "mem-123",
      "content": "Budget allocation...",
      "owner": "alice@company.com",
      "tags": ["budget"],
      "lineage": {
        "source": "meeting_notes",
        "parent_id": null
      },
      "similarity_score": 0.95
    }
  ],
  "total_found": 15,
  "accessible": 5,
  "policy": "User can only see own memories"
}
```

**Example:**
```bash
# Search for planning-related memories
memory.search(
  query="Q1 planning and budgeting",
  user="alice@company.com",
  top_k=5
)

# Returns only Alice's memories, even if others have similar content
# Shows: accessible=3 out of total_found=15
```

**Policy Filtering Behavior:**
- System searches entire database for matches
- Results show `total_found` (all matches in system)
- Results show `accessible` (matches user can see)
- Only accessible memories included in `results` array
- Similarity scores preserved for each result

---

### 4. **memory.lineage** - Access Memory Lineage Information

Retrieves the lineage (source and parent reference) of a memory with access control.

**Purpose**: Understand where a memory came from and its derivation chain.

**Parameters:**
- `memory_id` (string, required): The unique identifier of the memory
- `user` (string, required): User making the request (for policy enforcement)

**OPA Policy Checks:**
- ✅ User must own the memory to access its lineage
- ✅ Prevents unauthorized lineage access
- ✅ Lineage source is required field (always present)

**Returns:**
```json
{
  "memory_id": "mem-123",
  "content": "Budget allocation for marketing: $500k",
  "owner": "alice@company.com",
  "lineage": {
    "source": "meeting_notes",
    "parent_id": null
  },
  "lineage_source": "meeting_notes",
  "parent_reference": null
}
```

**Example:**
```bash
# Get lineage for Alice's memory
memory.lineage(
  memory_id="mem-123",
  user="alice@company.com"
)

# Returns: {"lineage_source": "meeting_notes", "parent_reference": null, ...}

# Access denied - different user
memory.lineage(
  memory_id="mem-123",
  user="bob@company.com"
)
# Returns: {"error": "Lineage access denied: User bob@company.com cannot access lineage..."}
```

**Lineage Sources (POC Level):**
- `user_input` - Directly entered by user
- `meeting_notes` - From meeting transcripts
- `document` - From documents/emails
- `ai_generated` - Generated by AI/system
- `derived` - Derived from other memories

---

### 5. **memory://{memory_id}** - Direct Resource Access

Access memory contents via the MCP resource protocol.

**Purpose**: Retrieve memory contents using the `memory://` protocol URI.

**Example:**
```
memory://7cxxxad7-b303-4xxf-9xx9-74a2626xxxx7
```

Returns the full memory object for direct access.

---

## OPA Policy Filtering

The Memory MCP server implements **OPA (Open Policy Agent) style policies** for access control. These policies ensure that users can only access memories they own.

### Policy Rules

#### Rule 1: Ownership-Based Access
```
Users can only read/view memories they own (unless admin)
```
- Applied to: `memory.get`, `memory.search`, `memory.lineage`
- Logic: `memory.owner == user`
- Admin Override: Yes

#### Rule 2: Ownership-Based Creation
```
Users can only create memories for themselves (unless admin)
```
- Applied to: `memory.store`
- Logic: `user == owner`
- Admin Override: Yes

#### Rule 3: Required Lineage
```
Lineage source must be provided and valid
```
- Applied to: `memory.store`
- Validation: Source field is mandatory
- Accepted Sources: user_input, meeting_notes, document, ai_generated, derived

#### Rule 4: Lineage Access Control
```
Users cannot access lineage of others' memories (unless admin)
```
- Applied to: `memory.lineage`
- Logic: User must own the memory to see its lineage
- Use Case: Prevents unauthorized information flow about memory sources

### Policy Decision Structure

Every policy decision follows this pattern:

```python
class PolicyDecision:
    allowed: bool        # Whether action is allowed
    reason: str         # Human-readable explanation
```

### Policy Enforcement Points

#### On Memory Storage (`memory.store`)
```
1. Check: User matches owner
2. Check: Lineage source is valid
3. Check: Lineage structure is correct
→ Decision: Allow or deny with reason
```

#### On Memory Retrieval (`memory.get`)
```
1. Check: Memory exists
2. Check: User owns memory
→ Decision: Return memory or access denied
```

#### On Memory Search (`memory.search`)
```
1. Search: Find semantically similar memories
2. Filter: Apply policy to all results
3. Return: Only accessible memories with scores
```

#### On Lineage Access (`memory.lineage`)
```
1. Check: Memory exists
2. Check: User owns memory
3. Return: Lineage information if allowed
```

### Policy in Action - Example Scenario

**Scenario**: Alice and Bob have memories in the system

**Alice's memories:**
- mem-001: "Q1 Budget Planning" (owner: alice@company.com)
- mem-002: "Product Roadmap" (owner: alice@company.com)
- mem-003: "Meeting Notes" (owner: alice@company.com)

**Bob's memories:**
- mem-004: "Sales Strategy" (owner: bob@company.com)
- mem-005: "Team Updates" (owner: bob@company.com)

**Test 1: Alice searches for "planning"**
```bash
memory.search(query="planning", user="alice@company.com", top_k=10)
```
**Result**: 
- Total found: 3 (system has matches)
- Accessible: 1 (only Alice's mem-001)
- Returns: [mem-001] with similarity score

**Test 2: Bob tries to access Alice's memory**
```bash
memory.get(memory_id="mem-001", user="bob@company.com")
```
**Result**: 
```json
{
  "error": "Access denied: User bob@company.com does not own this memory",
  "status": "forbidden"
}
```

**Test 3: Bob tries to create a memory for Alice**
```bash
memory.store(
  content="New Idea",
  owner="alice@company.com",
  user="bob@company.com",
  lineage={"source": "user_input"}
)
```
**Result**:
```json
{
  "error": "Policy denied: User bob@company.com cannot create memory for alice@company.com",
  "status": "forbidden"
}
```

---

## Memory Models Schema

The Memory MCP server uses Pydantic models for data validation and serialization.

### Memory Model

```python
class Memory(BaseModel):
    id: str                              # Unique identifier (UUID)
    content: str                         # The actual memory content
    owner: str                           # Owner email/identifier
    tags: List[str] = []                 # Classification tags
    lineage: Lineage                     # REQUIRED lineage information
    metadata: Dict = {}                  # Additional metadata
    embeddings: Optional[List[float]]    # Vector embeddings for similarity search
```

**Field Descriptions:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `id` | string | ✓ | Unique memory identifier (generated as UUID4) |
| `content` | string | ✓ | The memory content being stored |
| `owner` | string | ✓ | Email or identifier of the memory owner |
| `tags` | array[string] | ✗ | Tags for categorization (e.g., ["budget", "q1"]) |
| `lineage` | Lineage | ✓ | Source and parent reference (mandatory) |
| `metadata` | object | ✗ | Additional metadata (timestamps, context, etc.) |
| `embeddings` | array[float] | ✗ | Vector embeddings for semantic search |

**Example Memory Object:**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "content": "Q1 2024 Planning: Budget allocation for marketing is $500k, product launch in March",
  "owner": "alice@company.com",
  "tags": ["planning", "budget", "q1", "marketing"],
  "lineage": {
    "source": "meeting_notes",
    "parent_id": null
  },
  "metadata": {
    "created_at": "2024-01-15T10:30:00Z",
    "source_meeting": "Executive Alignment",
    "confidence": 0.95
  },
  "embeddings": [0.123, 0.456, 0.789, ...]
}
```

---

### Lineage Model

```python
class Lineage(BaseModel):
    source: str                  # Where the memory came from (REQUIRED)
    parent_id: Optional[str]     # Optional reference to parent memory
```

**Field Descriptions:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `source` | string | ✓ | Source of the memory (see Lineage Sources) |
| `parent_id` | string | ✗ | ID of parent memory if this is derived |

**Valid Lineage Sources:**

| Source | Use Case | Example |
|--------|----------|---------|
| `user_input` | User directly entered the memory | "User manually typed notes" |
| `meeting_notes` | Extracted from meeting transcript | "Executive Alignment meeting on Jan 15" |
| `document` | From document, email, or file | "Q1 Budget Planning Document" |
| `ai_generated` | Created by AI/system processing | "Summary generated from meeting transcript" |
| `derived` | Derived from other memories | "Combined insights from 3 prior memories" |

**Lineage Examples:**

**Simple Memory (No Parent):**
```json
{
  "source": "meeting_notes",
  "parent_id": null
}
```

**Derived Memory (With Parent):**
```json
{
  "source": "derived",
  "parent_id": "mem-001"
}
```

**Memory Chain:**
```
mem-001: "Meeting notes from Jan 15" (source: meeting_notes)
    ↓
mem-002: "Summary extracted from notes" (source: ai_generated, parent: mem-001)
    ↓
mem-003: "Combined with email insights" (source: derived, parent: mem-002)
```

---

### Data Flow

1. **Create Memory**
   ```
   User Request → Validate Policy → Generate Embeddings → Store in FAISS → Save Metadata
   ```

2. **Search Memory**
   ```
   Query → Generate Query Embedding → Search FAISS → Apply Policy Filter → Return Results
   ```

3. **Access Memory**
   ```
   Memory ID → Check Ownership → Load from Storage → Apply Policy → Return or Deny
   ```

4. **Lineage Tracking**
   ```
   Lineage Data → Validate Source → Store Parent Reference → Enable Traceability
   ```

---

## Dependencies

The project uses the following key dependencies:

- **fastmcp**: MCP server framework
- **pydantic**: Data validation and serialization
- **uvicorn**: ASGI server
- **faiss-cpu**: Vector similarity search (CPU version)
- **transformers**: Embedding models
- **numpy**: Numerical computing
- **torch**: Deep learning framework (CPU version)

---

## Architecture Overview

```
┌─────────────────────────────────────────┐
│         MCP Client / Inspector          │
└──────────────────┬──────────────────────┘
                   │
        ┌──────────▼──────────┐
        │   FastMCP Server    │
        │   (main.py)         │
        └──────────┬──────────┘
                   │
      ┌────────────┼────────────┐
      │            │            │
      ▼            ▼            ▼
┌──────────┐  ┌──────────┐  ┌──────────┐
│ Policy   │  │ Vector   │  │ Memory   │
│ Engine   │  │ Store    │  │ Store    │
│ (OPA)    │  │ (FAISS)  │  │ (Local)  │
└──────────┘  └──────────┘  └──────────┘
```

---

## Troubleshooting

### Docker Issues

**Issue**: Port 2000 already in use
```bash
# Find process using port 2000
netstat -ano | findstr :2000

# Kill the process or use different port
docker compose up -d -p 3000:2000
```

**Issue**: Docker image build fails
```bash
# Rebuild without cache
docker compose up -d --build --no-cache
```

### Inspector Connection Issues

**Issue**: Cannot connect to running server
```bash
# Verify server is running
docker ps

# Check logs
docker compose logs mcp-server

# Restart server
docker compose restart mcp-server
```

### Policy/Access Issues

**Issue**: "Access denied" for valid user
```bash
# Verify:
1. User parameter matches memory owner
2. Lineage source is valid for creation
3. User has necessary permissions
```

---

## Contributing

To extend this server:

1. Add new tools in `main.py`
2. Add policy rules in `services/policy.py`
3. Update models in `models/memory_models.py`
4. Test with MCP Inspector
5. Update documentation

---

