# Retrieval Pipeline Flow (Tenant-Aware, Black and White)

```mermaid
sequenceDiagram
    participant User
    participant ServiceA as Service A
    participant ServiceB as Service B
    participant Component1 as Component 1
    participant Component2 as Component 2

    User->>ServiceA: Request
    ServiceA->>Component1: Process Request
    Component1-->>ServiceA: Response
    ServiceA->>ServiceB: Forward Request
    ServiceB->>Component2: Further Processing
    Component2-->>ServiceB: Result
    ServiceB-->>User: Final Response

    Note over ServiceA,Component1: Service A uses Component 1 for processing.
    Note over ServiceB,Component2: Service B interacts with Component 2 for additional tasks.
```

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'background': '#ffffff',
    'primaryColor': '#ffffff',
    'primaryTextColor': '#000000',
    'primaryBorderColor': '#000000',
    'lineColor': '#000000',
    'secondaryColor': '#ffffff',
    'secondaryTextColor': '#000000',
    'secondaryBorderColor': '#000000',
    'tertiaryColor': '#ffffff',
    'tertiaryTextColor': '#000000',
    'tertiaryBorderColor': '#000000'
  }
}}%%
flowchart TD

A[POST /v1/retrieval] --> B[Validate headers and request fields]
B --> C[Normalize search_query]
C --> D{ingestion_id provided?}

D -->|Yes| E[Auto-detect source_id from ingestion records in PostgreSQL]
D -->|No| F[Use source_id from request if provided]
E --> G[Build validated RetrievalRequest]
F --> G

G --> H[Load tenant config by tenant_id + classification_context]
H --> I{Tenant config found and valid?}
I -->|No| X1[Return 4xx or 5xx error]
I -->|Yes| J[Extract tenant-level settings]

J --> J1[retrieval_method: semantic, hybrid, mmr, multi_query, or hyde]
J1 --> J2[model_name, embedding_model_id]
J2 --> J3[litellm_team_id, litellm_team_key]
J3 --> J4[rerank_chunks, retrieval_multiplication_factor]

J4 --> K[Compute effective_top_k and candidate_k]
K --> L[Build LiteLLMEmbeddingService using tenant credentials/settings]
L --> M[Generate query embedding from normalized query]
M --> N[Resolve Milvus collection name]
N --> O{ingestion_id provided?}

O -->|Yes| P[Fetch latest version from PostgreSQL (is_latest=true)]
O -->|No| Q[specified_version=None]
P --> R[Build cache key with tenant + query + settings]
Q --> R

R --> S{method_one_retrieval enabled?}
S -->|Yes| T[Append :m1 suffix to cache key]
S -->|No| U[Keep cache key unchanged]
T --> V[Redis cache lookup]
U --> V

V --> W{Cache hit and enough rows for requested page?}

W -->|Yes| CH1[Record cache hit metrics]
CH1 --> CH2[Paginate cached chunks]
CH2 --> CH3[Generate LLM answer]
CH3 --> CH4{method_one_retrieval enabled?}
CH4 -->|Yes| CH5[Phase 2 SA selection + load SA plan]
CH4 -->|No| CH6[Skip SA selection]
CH5 --> CH7[Return RetrievalResponse cache_hit=true]
CH6 --> CH7

W -->|No| CM1[Record cache miss path]
CM1 --> CM2{retrieval_method}

CM2 -->|hybrid| HY1[MilvusBM25SearchAdapter.hybrid_search]
CM2 -->|semantic| SE1[Milvus semantic search + threshold filter]
CM2 -->|mmr| MMR1[MMR: Pool-based with diversity optimization]
CM2 -->|multi_query| MQ1[Multi-query: LLM generates 5 variations + RRF fusion]
CM2 -->|hyde| HYD1[HyDE: Generate hypothetical doc + embed + search]
HY1 --> CM3[Build ChunkResult list]
SE1 --> CM3
MMR1 --> CM3
MQ1 --> CM3
HYD1 --> CM3

CM3 --> CM4[Take candidate_pool up to candidate_k]
CM4 --> CM5{rerank_chunks enabled in tenant config?}
CM5 -->|Yes| RR1[LLM rerank over candidate_pool]
CM5 -->|No| RR2[Use initial ranking]
RR1 --> CM6[Paginate final chunks]
RR2 --> CM6

CM6 --> CM7[Backfill source_id in chunks when needed]
CM7 --> CM8[Generate LLM answer]
CM8 --> CM9{method_one_retrieval enabled?}
CM9 -->|Yes| M11[Phase 2 SA selection + load SA plan]
CM9 -->|No| M12[Skip SA selection]
M11 --> CM10[Cache results and record cache set/error metrics]
M12 --> CM10
CM10 --> CM11[Return RetrievalResponse cache_hit=false]

X1 --> X2[retrieve_documents exception handler]
X2 --> X3[Return HTTP 500]

classDef bw fill:#ffffff,stroke:#000000,color:#000000,stroke-width:1px;
class A,B,C,D,E,F,G,H,I,J,J1,J2,J3,J4,K,L,M,N,O,P,Q,R,S,T,U,V,W,CH1,CH2,CH3,CH4,CH5,CH6,CH7,CM1,CM2,HY1,SE1,MMR1,MQ1,HYD1,CM3,CM4,CM5,RR1,RR2,CM6,CM7,CM8,CM9,M11,M12,CM10,CM11,X1,X2,X3 bw;
```
