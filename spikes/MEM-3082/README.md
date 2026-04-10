# Neo4j vs RDF/SPARQL Context Graph Spike

## Overview

Enterprise reasoning spike comparing Neo4j (Cypher) vs RDF/SPARQL for context graph traversal.

**Use Case:** Decision lineage and artifact derivation for digital transformation initiatives.

**Graph Model:**

Node Types:
- Intent: Strategic initiative
- Defaults: Baseline assumptions (industry, tone, risk)
- Format: Output structure/template
- Validation: Constraints/requirements
- Workstream: Decomposed work areas
- Capability: Technical/business capabilities
- Decision: Key decisions influencing outcomes
- Constraint: Limiting factors (data, technical)
- Artifact: Generated deliverable

Relationships:
- Intent -> Defaults, Format, Validation, Workstreams
- Workstream -> Capabilities
- Decision -> Capability
- Constraint -> Capability
- Artifact <- Workstreams, Decisions, Format

## Prerequisites

**IMPORTANT: Security Setup**

1. Copy `.env.example` to `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```

2. Edit `.env` and set your credentials:
   ```bash
   NEO4J_USER=your_username
   NEO4J_PASSWORD=your_secure_password
   FUSEKI_PASSWORD=your_secure_password
   ```
   
   **Note:** Fuseki username is always `admin` (hardcoded by the Docker image)

3. **Never commit `.env` to Git** — it's already in `.gitignore`

## Docker Setup

```yaml
services:
  neo4j:
    image: neo4j:5.18  # Pinned for reproducibility
    ports:
      - "7474:7474"
      - "7687:7687"
    environment:
      NEO4J_AUTH: ${NEO4J_USER}/${NEO4J_PASSWORD}  # From .env file

  fuseki:
    image: stain/jena-fuseki:5.0.0  # Pinned for reproducibility
    ports:
      - "3030:3030"
    environment:
      ADMIN_PASSWORD: ${FUSEKI_PASSWORD}  # From .env file (username is always 'admin')
    command: ["--update", "--mem", "/ds"]
```

## How to Run

```bash
docker compose up -d
```

WSL alternative (from repository root):

```bash
cd spikes/MEM-3082
docker compose up -d
```

Neo4j Browser: http://localhost:7474
Fuseki Query UI: http://localhost:3030/#/dataset/ds/query

> Note: The Fuseki home page may show "Loading..." — use the direct query URL above.

## Automated Testing Options

### Option 1: Full Automated Flow (Recommended for First Run)

**Docker exec-based** — starts containers, seeds, benchmarks:

```powershell
powershell -ExecutionPolicy Bypass -File .\benchmark.ps1
```

This will:
1. Start containers (`docker compose up -d`)
2. Wait for services to be ready
3. Seed Neo4j with Context Graph model (17 nodes, 24 relationships)
4. Seed Fuseki with RDF triples (82 triples from data.ttl)
5. Run benchmark queries (Cypher and SPARQL)
6. Generate results in `results/` folder

**Requires:** Docker exec access (may not work in all WSL configurations)

### Option 2: Check & Seed If Needed

**HTTP-based** — checks data, reseeds if missing, runs queries:

```powershell
powershell -ExecutionPolicy Bypass -File .\check-and-capture.ps1
```

**Requires:** Containers already running (`docker compose up -d`)

### Option 3: Benchmark Only (Fast Iteration)

**HTTP-based** (no docker exec required) — runs queries against existing data:

```powershell
powershell -ExecutionPolicy Bypass -File .\run-benchmark.ps1
```

**Requires:** Containers running AND data already seeded

**Use when:** Iterating on query performance or modifying result formatting

## Manual Testing

### Neo4j (Cypher)

Open http://localhost:7474, authenticate with credentials from your `.env` file, run:

**Q1: Full traversal from Intent**
```cypher
MATCH p=(intent:Intent {id: 'intent1'})-[*1..5]->(downstream)
RETURN p;
```

**Q2: Capabilities influenced by Decisions and Constraints**
```cypher
MATCH (d:Decision)-[:APPLIES_TO]->(cap:Capability)<-[:CONSTRAINS]-(c:Constraint)
RETURN cap.name AS capability,
       COLLECT(DISTINCT d.decision) AS decisions,
       COLLECT(DISTINCT c.constraint) AS constraints;
```

**Q3: Artifact lineage trace**
```cypher
MATCH p=(artifact:Artifact {id: 'art1'})-[:DERIVED_FROM|INFLUENCED_BY|FORMATTED_BY*1..3]->(source)
RETURN p;
```

**Q4: Depth-limited (3 hops)**
```cypher
MATCH p=(intent:Intent {id: 'intent1'})-[*1..3]->(node)
RETURN p;
```

### Fuseki (SPARQL)

Open http://localhost:3030, select dataset `/ds`, run:

**Q1: Traversal from Intent**
```sparql
PREFIX ex: <http://example.com/>
SELECT DISTINCT ?downstream WHERE {
  ex:intent1 (ex:governedBy|ex:constrainedBy|ex:validatedBy|ex:decomposesInto
             |ex:includes|ex:appliesTo|ex:constrains
             |ex:derivedFrom|ex:influencedBy|ex:formattedBy)+ ?downstream .
}
```

**Q2: Capabilities affected by Decisions and Constraints**
```sparql
PREFIX ex: <http://example.com/>
SELECT ?cap ?decision ?constraint WHERE {
  ?decision a ex:Decision .
  ?decision ex:appliesTo ?cap .
  ?constraint ex:constrains ?cap .
}
```

**Q3: Artifact lineage**
```sparql
PREFIX ex: <http://example.com/>
SELECT ?source WHERE {
  ex:art1 (ex:derivedFrom|ex:influencedBy|ex:formattedBy)+ ?source .
}
```

**Q4: Depth-limited (simulate with OPTIONAL)**
```sparql
PREFIX ex: <http://example.com/>
SELECT ?node1 ?node2 ?node3 WHERE {
  ex:intent1 ?p1 ?node1 .
  OPTIONAL { ?node1 ?p2 ?node2 .
    OPTIONAL { ?node2 ?p3 ?node3 } }
}
```

## Comparison

### Query Ergonomics

| Aspect | Neo4j (Cypher) | RDF/SPARQL (Fuseki) |
|---|---|---|
| Multi-hop traversal | `[*1..5]` - one token | Must enumerate all property names explicitly |
| Depth limiting | Native `*1..3` | Must nest OPTIONAL blocks manually |
| Intersection query | Direct pattern match on shared node | FILTER EXISTS or explicit join |
| Lineage (union edge types) | `[:A\|B\|C*1..3]` - concise | `(ex:a\|ex:b\|ex:c)+` - similar |
| Readability | High - mirrors graph intent | Moderate - triple-pattern mental model |
| Developer onboarding | Low friction | Higher - RDF/SPARQL learning curve |

### When to Use Which

| Scenario | Recommendation |
|---|---|
| Journey DAG traversal / decision lineage / artifact tracing | Neo4j |
| Depth-limited traversal in an operational app | Neo4j |
| Semantic interoperability with W3C ontologies | RDF/SPARQL |
| Cross-system knowledge graph with inference (RDFS/OWL) | RDF/SPARQL |

### Cost Analysis

| Tier | Neo4j | RDF/SPARQL |
|---|---|---|
| Self-hosted | Free - Community Edition | Free - Apache Jena Fuseki |
| Free cloud | AuraDB Free (200K nodes) | None |
| Entry paid cloud | AuraDB Pro ~$65/mo | AWS Neptune ~$73/mo |
| Mid tier | AuraDB Business ~$200-400/mo | Stardog Cloud ~$500-1000/mo |
| Enterprise | Negotiated - $30K-$100K+/yr | Stardog/GraphDB - similar range |

Operational cost note: Neo4j has lower developer time cost (faster query authoring, intuitive Cypher)
and lower operational overhead (single service vs SPARQL endpoint + ontology layer).

**Verdict:** Neo4j is better suited for enterprise reasoning and context graph traversal workloads.
RDF/SPARQL is the better choice when semantic interoperability or ontology-driven inference is required.

## Benchmark Results

Run `run-benchmark.ps1` to generate:
- `results/neo4j-summary.md` - Query execution profiles
- `results/sparql-summary.md` - Query latency metrics
- `results/kpi-summary.md` - Overall comparison

### Live Measured Results (Context Graph Model - 2026-04-09)

| Query | Neo4j (ms) | SPARQL (ms) | Notes |
|---|---|---|---|
| Q1: Full traversal (1..5 hops) | 132 | 54 | Neo4j JVM cold start on first query |
| Q2: Decision + Constraint intersection | 37 | 48 | |
| Q3: Artifact lineage | 28 | 70 | |
| Q4: Depth-limited (3 hops) | 30 | 58 | |
| **Avg (warm Q2-Q4)** | **32 ms** | **59 ms** | Neo4j 45% faster warm |
| **Avg (all 4)** | **57 ms** | **58 ms** | Near-identical on tiny dataset |

### KPI Summary

| KPI | Neo4j | RDF/SPARQL |
|---|---|---|
| Query latency | Lower for traversal-heavy queries (warm) | Lower raw endpoint on first/cold query |
| Query complexity | Shorter, more direct Cypher | More verbose - explicit property paths required |
| Developer effort | Lower onboarding and iteration effort | Higher learning and modeling effort |
| Traversal efficiency | Strong - native multi-hop, operator diagnostics | Weaker - join-based, black-box endpoint |
| Operational complexity | Simpler runtime operations | Higher - SPARQL endpoint + dataset config |
| Cost (cloud entry) | AuraDB Free tier -> ~$65/mo | No free tier -> ~$73/mo (Neptune) |

### Previous Run (Simple JourneyStep Model - 2026-04-07)

| Metric | Neo4j | RDF/SPARQL |
|---|---|---|
| Query time | 1475 ms (PROFILE instrumented, 4 rows, 51 DbHits) | 28 ms wall-clock |
| Note | PROFILE adds significant overhead vs raw MATCH | Real wall-clock via curl |

See `results/observed-run-2026-04-07.md` for full details.

## Data Files

- `cypher-and-rdf.txt` - Sample Cypher CREATE statements and SPARQL queries
- `data.ttl` - RDF Turtle representation of Context Graph
- `benchmark.ps1` - Original seed and benchmark script (docker exec based)
- `run-benchmark.ps1` - HTTP-based benchmark (no docker exec required)
- `CONTEXT-GRAPH-MODEL.md` - Full model documentation with cost and comparison analysis
- `TESTING-GUIDE.md` - Step-by-step manual testing guide

## How to Benchmark

1. Start services:
```bash
docker compose up -d
```

2. Run HTTP-based benchmark (recommended):
```powershell
powershell -ExecutionPolicy Bypass -File .\run-benchmark.ps1
```

3. Review results:
```powershell
type .\results\kpi-summary.md
type .\results\neo4j-summary.md
type .\results\sparql-summary.md
```

4. Optional Neo4j Browser PROFILE:
```cypher
PROFILE MATCH p=(intent:Intent {id: 'intent1'})-[*1..5]->(downstream)
RETURN intent.name, count(downstream);
```

5. Optional SPARQL validation:
```bash
curl -G "http://localhost:3030/ds/query" \
  --data-urlencode "query=PREFIX ex: <http://example.com/> SELECT (COUNT(*) AS ?count) WHERE { ?s ?p ?o }"
```

## Conclusion

On the current Context Graph dataset (17 nodes), Neo4j and SPARQL are near-identical in average
latency (57 ms vs 58 ms). However Neo4j is 45% faster on warm queries (32 ms vs 59 ms avg Q2-Q4),
produces cleaner result shapes (Q4: 12 unique nodes vs 44 OPTIONAL rows), and requires significantly
less query verbosity for traversal workloads.

Neo4j remains the recommended operational backend for Journey Builder DAG traversal and enterprise
reasoning graphs. RDF/SPARQL remains stronger for semantic interoperability and ontology-driven use cases.
