# Context Graph Model: Enterprise Reasoning Structure

## Model Overview

The Context Graph represents enterprise decision-making and artifact generation as a traceable, queryable graph structure.

**Purpose:** Enable reasoning trace capture for AI-driven business planning and transformation initiatives.

**Domain:** Digital transformation pitch generation (insurance sector example)

---

## Node Types

### Intent
**Purpose:** Root strategic initiative  
**Properties:**
- `id`: Unique identifier
- `name`: Initiative name
- `domain`: Business domain

**Example:** Digital Transformation Pitch for Insurance

### Defaults
**Purpose:** Baseline assumptions governing the initiative  
**Properties:**
- `industry`: Target industry
- `tone`: Communication style
- `riskProfile`: Risk tolerance

**Example:** Insurance industry, executive tone, conservative risk

### Format
**Purpose:** Output structure/template specification  
**Properties:**
- `type`: Document/deliverable type
- `waves`: Number of phases/iterations

**Example:** 3-wave roadmap document

### Validation
**Purpose:** Requirements and constraints for valid outcomes  
**Properties:**
- `regulatoryRequired`: Compliance mandatory
- `allowGreenfield`: Can propose new builds

**Example:** Must comply with regulations, no greenfield allowed

### Workstream
**Purpose:** Decomposed work areas within initiative  
**Properties:**
- `name`: Workstream name

**Examples:** Business Objectives, Core Modernization, Data Strategy, Regulatory Compliance, Governance

### Capability
**Purpose:** Technical or business capabilities targeted for change  
**Properties:**
- `name`: Capability name

**Examples:** Claims Processing, Billing System, Policy Administration, Integration Layer

### Decision
**Purpose:** Key decisions that influence execution  
**Properties:**
- `decision`: Decision made
- `rationale`: Justification

**Example:** Prioritize Claims Processing (High ROI)

### Constraint
**Purpose:** Limiting factors affecting implementation  
**Properties:**
- `type`: Constraint category
- `constraint`: Specific limitation

**Examples:**
- Data: PII Data Handling
- Technical: Existing Core System

### Artifact
**Purpose:** Generated deliverable/output  
**Properties:**
- `name`: Artifact name
- `status`: Current state

**Example:** 3-Wave Transformation Roadmap (Draft)

---

## Relationships

### Intent → Defaults (GOVERNED_BY)
Intent is governed by baseline assumptions

### Intent → Format (CONSTRAINED_BY)
Intent output must conform to specified format

### Intent → Validation (VALIDATED_BY)
Intent must satisfy validation criteria

### Intent → Workstream (DECOMPOSES_INTO)
Intent breaks down into multiple workstreams

### Workstream → Capability (INCLUDES)
Workstream targets specific capabilities

### Decision → Capability (APPLIES_TO)
Decision directly affects capability prioritization

### Constraint → Capability (CONSTRAINS)
Constraint limits capability implementation

### Artifact ← Workstream (DERIVED_FROM)
Artifact is derived from workstream analysis

### Artifact ← Decision (INFLUENCED_BY)
Artifact content is influenced by decisions

### Artifact ← Format (FORMATTED_BY)
Artifact structure follows format specification

---

## Graph Topology

```
Intent (ROOT)
  ├─[GOVERNED_BY]────→ Defaults
  ├─[CONSTRAINED_BY]─→ Format ────[FORMATTED_BY]──→ Artifact
  ├─[VALIDATED_BY]───→ Validation
  └─[DECOMPOSES_INTO]→ Workstream(s)
         ├─[INCLUDES]→ Capability ←─[APPLIES_TO]──── Decision
         │                  ↑                            │
         │                  └──[CONSTRAINS]── Constraint │
         └─[DERIVED_FROM]────────────────────────────────→ Artifact
                                                           ↑
                                                    [INFLUENCED_BY]
```

---

## Query Patterns

### Traversal Queries

**Full Expansion from Intent:**
```cypher
MATCH p=(intent:Intent)-[*1..5]->(downstream)
RETURN p;
```
Use case: Visualize entire reasoning graph

**Filtered Traversal:**
```cypher
MATCH (intent:Intent)-[:DECOMPOSES_INTO]->(ws:Workstream)-[:INCLUDES]->(cap:Capability)
WHERE cap.name CONTAINS 'Claims'
RETURN intent, ws, cap;
```
Use case: Find all workstreams targeting specific capability

### Intersection Queries

**Capabilities with Both Decisions and Constraints:**
```cypher
MATCH (d:Decision)-[:APPLIES_TO]->(cap:Capability)<-[:CONSTRAINS]-(c:Constraint)
RETURN cap, COLLECT(d) AS decisions, COLLECT(c) AS constraints;
```
Use case: Identify high-impact, high-complexity capabilities

### Lineage Queries

**Artifact Provenance:**
```cypher
MATCH p=(artifact:Artifact)-[:DERIVED_FROM|INFLUENCED_BY|FORMATTED_BY*1..3]->(source)
RETURN p;
```
Use case: Explain how artifact was generated

**Reverse Impact Analysis:**
```cypher
MATCH (dec:Decision)-[:APPLIES_TO]->(cap:Capability)<-[:INCLUDES]-(ws:Workstream)
      <-[:DECOMPOSES_INTO]-(intent:Intent)
WHERE dec.id = 'dec1'
RETURN intent, ws, cap;
```
Use case: Trace decision back to originating intent

### Depth-Limited Queries

**3-Hop Neighborhood:**
```cypher
MATCH p=(start:Intent)-[*1..3]->(node)
RETURN p;
```
Use case: Prevent query explosion on large graphs

---

## Design Principles

### Traceability
Every artifact must be traceable back to source workstreams, decisions, and format specs.

### Composability
Nodes can be queried independently or composed into complex reasoning chains.

### Semantic Clarity
Relationship names explicitly convey intent (GOVERNED_BY vs generic RELATES_TO).

### Traversal Efficiency
Model optimized for multi-hop queries common in reasoning/lineage use cases.

---

## Comparison: Simple vs Context Graph

| Aspect | Simple Graph (JourneyStep) | Context Graph (Enterprise Reasoning) |
|--------|----------------------------|--------------------------------------|
| **Node Types** | 3 (JourneyStep, ContextFrame, Entity) | 9 (Intent, Defaults, Format, Validation, Workstream, Capability, Decision, Constraint, Artifact) |
| **Relationships** | 3 (NEXT, USES, RELATES_TO) | 10 (GOVERNED_BY, CONSTRAINED_BY, VALIDATED_BY, DECOMPOSES_INTO, INCLUDES, APPLIES_TO, CONSTRAINS, DERIVED_FROM, INFLUENCED_BY, FORMATTED_BY) |
| **Use Case** | Workflow orchestration | Decision lineage, artifact derivation |
| **Traversal Depth** | Shallow (1-2 hops) | Deep (3-5 hops) |
| **Complexity** | Linear/DAG | Multi-path, intersection-heavy |

---

## Extension Points

### Additional Node Types
- **Risk:** Risk factors identified
- **Stakeholder:** Key stakeholders involved
- **Timeline:** Temporal milestones
- **Dependency:** External dependencies

### Additional Relationships
- (Capability)-[:DEPENDS_ON]->(Capability): Capability dependencies
- (Decision)-[:MITIGATES]->(Risk): Risk mitigation
- (Stakeholder)-[:APPROVES]->(Artifact): Approval workflow
- (Timeline)-[:SCHEDULES]->(Workstream): Temporal planning

### Advanced Queries
- **Critical Path:** Longest dependency chain
- **Bottleneck Analysis:** Most constrained capabilities
- **Stakeholder Impact:** Artifacts affecting specific stakeholders
- **Risk Propagation:** Risks affecting multiple workstreams

---

## Implementation Notes

### Neo4j
- Index on `id` properties for fast lookups
- Use `PROFILE` to optimize VarLengthExpand queries
- Consider unique constraints for referential integrity

### RDF/SPARQL
- Use property paths (`+`, `*`) for multi-hop traversal
- FILTER EXISTS for intersection queries
- Consider RDFS/OWL for inference (e.g., transitive relationships)

---

## Data Deep Dive: What Was Inserted and Why

### The Scenario

The graph represents a real-world enterprise scenario: an AI system generating a
"Digital Transformation Pitch" for an insurance company. Every node is a piece of
context the AI needs to reason about before producing any output.

### The 17 Nodes Explained

**Intent (1 node) — the root, the "why"**

```
intent1: "Digital Transformation Pitch" (domain: Insurance)
```

The top-level goal. Everything else in the graph exists because of this node.
In a real AI system, this is what the user typed or requested.

---

**Defaults (1 node) — baseline assumptions baked in before anything starts**

```
def1: industry=Insurance, tone=Executive, riskProfile=Conservative
```

Before the AI generates anything, it knows: talk to executives, stay conservative,
this is insurance. These are implicit rules the system applies without being asked.
Changing the Defaults node changes the character of everything downstream.

---

**Format (1 node) — what the output must look like**

```
fmt1: type=RoadmapDocument, waves=3
```

The deliverable must be a 3-wave transformation roadmap. The AI does not choose
the format — it is prescribed here and enforced via the CONSTRAINED_BY relationship.
The Artifact node inherits this structure via FORMATTED_BY.

---

**Validation (1 node) — hard constraints on what is allowed**

```
val1: regulatoryRequired=true, allowGreenfield=false
```

Two hard rules: regulatory compliance is mandatory, and you cannot propose building
from scratch. Legacy modernisation only. These are guardrails the AI cannot cross.

---

**Workstreams (5 nodes) — the transformation broken into work areas**

```
ws1: Business Objectives
ws2: Core Modernization    <- this one owns the capabilities
ws3: Data Strategy
ws4: Regulatory Compliance
ws5: Governance
```

These are the chapters of the roadmap. ws2 is the most structurally significant —
it is the only workstream with Capability nodes beneath it, making it the technical
core of the transformation.

---

**Capabilities (4 nodes) — the specific systems being modernised (all under ws2)**

```
cap1: Claims Processing      <- highest priority target
cap2: Billing System
cap3: Policy Administration  <- most constrained node in the graph
cap4: Integration Layer
```

Real insurance core systems. cap3 (Policy Administration) is the most constrained
node — both data constraints (PII) and technical constraints (legacy lock-in) apply
to it simultaneously.

---

**Decision (1 node) — a key strategic call that was made**

```
dec1: "Prioritize Claims Processing" — rationale: High ROI
```

Someone decided Claims Processing gets done first. This decision is traceable — it
directly targets cap1 and flows into the artifact via INFLUENCED_BY. If this decision
changes, the graph shows exactly what downstream nodes are affected.

---

**Constraints (2 nodes) — things that limit what can be done**

```
con1: PII Data Handling (Data constraint)       -> affects cap1, cap3
con2: Existing Core System (Technical constraint) -> affects cap2, cap3
```

- con1: Claims Processing and Policy Administration both handle personally identifiable
  data — extra regulatory care required
- con2: Billing and Policy Administration are locked to existing legacy systems — they
  cannot be replaced wholesale, only modernised

---

**Artifact (1 node) — the output that gets generated**

```
art1: "3-Wave Transformation Roadmap" (status: Draft)
```

The final deliverable. Its provenance is fully traceable: derived from ws1/ws2/ws3,
influenced by dec1, formatted by fmt1. If anyone asks "why does this roadmap look
this way?", the graph answers it.

---

### The 24 Relationships — How It All Connects

```
intent1 --GOVERNED_BY-----> def1         (rules of the game)
intent1 --CONSTRAINED_BY--> fmt1         (must produce this format)
intent1 --VALIDATED_BY----> val1         (must pass these checks)
intent1 --DECOMPOSES_INTO-> ws1..ws5     (5 workstreams)

ws2 --INCLUDES--> cap1, cap2, cap3, cap4 (4 capabilities)

dec1 --APPLIES_TO--> cap1               (decision targets Claims Processing)

con1 --CONSTRAINS--> cap1, cap3         (PII affects 2 capabilities)
con2 --CONSTRAINS--> cap2, cap3         (legacy lock-in affects 2 capabilities)

art1 --DERIVED_FROM---> ws1, ws2, ws3   (3 workstream sources)
art1 --INFLUENCED_BY--> dec1            (shaped by the prioritization decision)
art1 --FORMATTED_BY---> fmt1            (structure comes from format spec)
```

Key observation: cap3 (Policy Administration) is the most constrained node —
both con1 and con2 point at it. This makes it the highest-complexity, highest-risk
capability in the transformation despite not being the highest priority.

---

### The 4 Queries — What They Actually Ask

**Q1 — "Show me everything downstream of the intent"**

Starting from intent1, follow any relationship up to 5 hops deep. This is the full
reasoning graph expansion — used to visualise the complete decision context.

Result: 12 unique nodes reachable. Note that dec1, con1, con2, and art1 are NOT
reachable from intent1 — they connect from the side, not downstream of intent.
This matters: the Artifact is an output, not a decomposition of the intent.

**Q2 — "Which capabilities are under both a Decision AND a Constraint?"**

An intersection query — find nodes where two independent influence chains meet.
This identifies capabilities that are both high-priority (targeted by a decision)
and high-complexity (limited by a constraint).

Result: Only Claims Processing (cap1). It has dec1 pointing at it AND con1
constraining it. High priority and high compliance burden simultaneously — the
most important finding for a transformation planner.

**Q3 — "Explain how the Artifact was produced — trace it backward"**

Start from art1 and follow DERIVED_FROM, INFLUENCED_BY, FORMATTED_BY edges backward.
This is full provenance tracing — answering "why does this document exist and what
shaped it?"

Result: 5 backward paths to ws1 (Business Objectives), ws2 (Core Modernization),
ws3 (Data Strategy), dec1 (the prioritization decision), and fmt1 (the format spec).
Every aspect of the artifact is explained by the graph.

**Q4 — "Show everything within 3 hops of intent — with a depth cap"**

Same as Q1 but stopping at 3 hops. Used in production to prevent query explosion
on larger graphs where unrestricted traversal would touch millions of nodes.

Result: 12 unique nodes — same as Q1 because this graph is at most 3 hops deep
from intent1. On a larger real-world graph these numbers would diverge significantly.

---

## KPI Outcomes: Reading the Results

### Latency Numbers and What They Mean

From observed benchmark runs (Context Graph, 17 nodes):

| Query | Neo4j | SPARQL | What it tests |
|---|---|---|---|
| Q1: Full traversal (1..5 hops) | ~200 ms | ~100 ms | Cold start + full expansion |
| Q2: Decision + Constraint intersect | ~40 ms | ~55 ms | Warm intersection pattern |
| Q3: Artifact lineage | ~50 ms | ~50 ms | Union path traversal |
| Q4: Depth-limited (3 hops) | ~50 ms | ~50 ms | Depth-limited traversal |

**Why SPARQL appears faster on Q1:** Neo4j Q1 includes JVM query plan compilation
on the first call — a one-time cost. Q2-Q4 on Neo4j average ~47ms vs SPARQL's ~52ms.
Warm queries favour Neo4j.

**Why the dataset size caveat matters:** At 17 nodes, both systems are effectively
instant for real use. The latency differences are noise at this scale. The meaningful
differences emerge at millions of nodes, which is where Neo4j's index-free adjacency
architecture scales better than join-based traversal.

### The Q4 Result Shape Gap — More Important Than Latency

This is the most practically significant finding:

- Neo4j Q4 returns **12 clean unique nodes** — directly usable in application code
- SPARQL Q4 returns **44 rows** — includes null combinations from nested OPTIONAL blocks

```
# Neo4j result for Q4 — clean, ready to use
node: def1
node: fmt1
node: val1
node: ws1 ... ws5
node: cap1 ... cap4

# SPARQL result for Q4 — partial matches with nulls
node1=def1,  node2=null, node3=null
node1=fmt1,  node2=null, node3=null
node1=ws2,   node2=cap1, node3=null
node1=ws2,   node2=cap1, node3=null   <- duplicates
... 44 rows total
```

A developer consuming the Neo4j result writes zero post-processing code.
A developer consuming the SPARQL result must deduplicate, filter nulls, and
flatten the structure before it is usable. That hidden cost does not show up
in the latency benchmark.

### The Query Complexity Gap

To traverse all relationships from a node in Neo4j:
```cypher
[*1..5]    <- 6 characters, covers all relationship types automatically
```

To do the same in SPARQL — you must enumerate every property name:
```sparql
(ex:governedBy|ex:constrainedBy|ex:validatedBy|ex:decomposesInto
|ex:includes|ex:appliesTo|ex:constrains
|ex:derivedFrom|ex:influencedBy|ex:formattedBy)+
```

And if someone adds an 11th relationship type later, the SPARQL query silently
returns incomplete results unless manually updated. Neo4j [*1..5] picks it up
automatically.

### The Diagnostics Gap

Neo4j PROFILE gives full operator visibility:
```
VarLengthExpand(All) | DbHits: 51 | Rows: 12 | Memory: 136 bytes
NodeByLabelScan       | DbHits: 1  | Rows: 1
```

SPARQL gives only wall-clock time. There is no equivalent to PROFILE — you cannot
see which part of the query is slow, how many triples were scanned, or what join
order was chosen. This makes production debugging significantly harder.

### One-Line Verdict

On this dataset, latency is effectively a tie. Neo4j wins on developer ergonomics,
result shape cleanliness, execution diagnostics, and cloud cost (free tier exists).
SPARQL wins if semantic interoperability with external ontologies or inference is
required — which this use case does not need.

---

## Business Value

**For Business:**
- Transparent decision rationale
- Traceable artifact derivation
- Impact analysis for changing requirements

**For AI:**
- Structured reasoning capture
- Context-aware generation
- Explainable AI outputs

**For Governance:**
- Compliance audit trail
- Risk traceability
- Decision accountability

---

## Neo4j vs RDF/SPARQL: Technology Comparison

### Query Ergonomics

| Aspect | Neo4j (Cypher) | RDF/SPARQL (Fuseki) |
|---|---|---|
| Multi-hop traversal | `[*1..5]` — one token | Property paths or nested OPTIONAL blocks |
| Depth limiting | Native `*1..3` syntax | Must manually nest OPTIONAL |
| Intersection query | Direct pattern match on shared node | `FILTER EXISTS` — more verbose |
| Lineage (union of edge types) | `[:A\|B\|C*1..3]` — concise | `(ex:a\|ex:b\|ex:c)+` — similar verbosity |
| Readability | High — visual pattern mirrors graph intent | Moderate — triple patterns require mental reassembly |
| Developer onboarding | Low friction — intuitive ASCII-art syntax | Higher — requires RDF/triple-store mental model |

### Traversal Architecture

| Aspect | Neo4j | RDF/SPARQL |
|---|---|---|
| Storage model | Native property graph — nodes and typed relationships | Triple store — every fact is `subject → predicate → object` |
| Traversal mechanism | Index-free adjacency — follows pointer chains directly | Join-based — pattern matching across triple index |
| Multi-hop performance | Scales naturally — each hop is a pointer follow | Degrades with depth — each hop is an additional join |
| Execution diagnostics | Full operator tree: `VarLengthExpand`, `DbHits`, `Rows` | Black-box endpoint latency only (no operator visibility) |

### When to Use Which

| Scenario | Recommendation | Reason |
|---|---|---|
| Journey DAG traversal | **Neo4j** | Native multi-hop, shorter queries |
| Decision lineage tracing | **Neo4j** | `DERIVED_FROM\|INFLUENCED_BY` in one path expression |
| Artifact provenance queries | **Neo4j** | Bidirectional traversal with union relationship types |
| Depth-limited neighborhood | **Neo4j** | `*1..3` vs nested OPTIONAL — no contest |
| Semantic interoperability (W3C standards) | **RDF/SPARQL** | Standards-based, plugs into OWL/RDFS ecosystems |
| Cross-system ontology integration | **RDF/SPARQL** | Triples map directly to external ontologies |
| Inference / reasoning over schema | **RDF/SPARQL** | RDFS/OWL inference built into triple stores |
| Operational app backend | **Neo4j** | Lower operational complexity, mature drivers |

---

## Cost Analysis

### Self-Hosted (This Spike Setup)

| Component | Neo4j | Fuseki (Apache Jena) |
|---|---|---|
| License | Free — Community Edition | Free — Apache 2.0 open source |
| Hosting | Docker container — no cost | Docker container — no cost |
| Setup effort | Low — single container, browser UI | Low — single container, web UI |

### Managed Cloud

| Provider | Neo4j | RDF/SPARQL |
|---|---|---|
| **Free tier** | Neo4j AuraDB Free — up to 200K nodes, 400K relationships | None (AWS Neptune, Stardog have no free tier) |
| **Entry paid** | AuraDB Professional — ~$65/mo (4GB RAM) | AWS Neptune — ~$0.10/hr (~$73/mo) per instance |
| **Mid-tier** | AuraDB Business — ~$200–400/mo | Stardog Cloud — ~$500–1000/mo |
| **Enterprise** | Neo4j Enterprise — negotiated, typically $30K–$100K+/yr | Stardog/GraphDB Enterprise — similar range |

### Operational Cost Factors

| Factor | Neo4j | RDF/SPARQL |
|---|---|---|
| Developer time (query authoring) | Lower — Cypher is faster to write and debug | Higher — SPARQL is more verbose and harder to debug |
| Modeling effort | Lower — schema-flexible property graph | Higher — requires ontology design upfront |
| Ops complexity | Single service, well-documented runbooks | SPARQL endpoint + triple store config + possible inference layer |
| Tooling ecosystem | Rich — Neo4j Browser, Bloom, GDS library | Moderate — Fuseki UI, Protégé, limited BI tool support |

### Cost Verdict for This Use Case

> For **operational traversal** (Journey Builder DAG, decision lineage, artifact derivation):
> **Neo4j AuraDB** is lower total cost. Free tier covers spike/prototype; paid tier is cheaper than Neptune equivalent.
>
> For **semantic interoperability** or **ontology-driven integration**:
> **RDF/SPARQL** is justified despite higher cost — it eliminates custom translation layers.

---

## Performance Benchmark Results

> Run `benchmark.ps1` to regenerate. Results below are from the latest observed run.

### Observed Metrics (Context Graph Model)

| Query | Neo4j PROFILE | SPARQL Latency |
|---|---|---|
| Q1: Full traversal (intent → all downstream, 5 hops) | PROFILE overhead included | Measured via PowerShell Stopwatch |
| Q2: Decision ∩ Constraint intersection | Direct pattern match | `FILTER EXISTS` join |
| Q3: Artifact lineage (3 sources) | Union path expression | Property path alternation |
| Q4: Depth-limited (3 hops) | Native `*1..3` | Nested OPTIONAL |

### Interpretation

- Neo4j `PROFILE` time includes query plan instrumentation overhead — raw `MATCH` latency is much lower.
- SPARQL figures are wall-clock endpoint latency — no operator detail available.
- On a tiny dataset (17 nodes), both are effectively instant for real use. Differences emerge at scale (millions of nodes).
- Neo4j advantage grows with traversal depth and relationship diversity — exactly the pattern this Context Graph exhibits.

---

## Previous Spike: Simple Journey Model (for reference)

The original spike used a simpler model (3 node types, 3 relationship types) before the Context Graph was introduced:

| Aspect | Simple Model (JourneyStep) | Context Graph (Enterprise Reasoning) |
|---|---|---|
| Node types | 3 (JourneyStep, ContextFrame, Entity) | 9 (Intent, Defaults, Format, Validation, Workstream, Capability, Decision, Constraint, Artifact) |
| Relationships | 3 (NEXT, USES, RELATES_TO) | 10 (GOVERNED_BY, CONSTRAINED_BY, VALIDATED_BY, DECOMPOSES_INTO, INCLUDES, APPLIES_TO, CONSTRAINS, DERIVED_FROM, INFLUENCED_BY, FORMATTED_BY) |
| Use case | Workflow step sequencing | Decision lineage, artifact derivation, governance tracing |
| Traversal depth | Shallow (1–2 hops) | Deep (3–5 hops, intersection-heavy) |
| Observed Neo4j time | 1475 ms (PROFILE, 4 rows, 51 DbHits) | Re-run benchmark.ps1 for current model metrics |
| Observed SPARQL time | 28 ms wall-clock | Re-run benchmark.ps1 for current model metrics |
