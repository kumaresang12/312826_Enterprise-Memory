# Testing Guide: Context Graph Model

---

## Prerequisites

**IMPORTANT: Set up credentials before running any tests**

1. Copy `.env.example` to `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```

2. Edit `.env` and configure your credentials:
   ```bash
   NEO4J_USER=your_username
   NEO4J_PASSWORD=your_secure_password
   FUSEKI_PASSWORD=your_secure_password
   ```

   **Note:** Fuseki username is always `admin` (hardcoded by the Docker image)

3. **Never commit `.env` to Git** — it's already in `.gitignore`

---

## How to Run & Test - Step by Step

### Step 1: Start Containers (WSL)

Open your WSL terminal and navigate to this spike's directory from the repository root:

```bash
cd spikes/MEM-3082
docker compose up -d
```

Verify both containers are running:

```bash
docker compose ps
```

Both `neo4j` and `fuseki` should show status `Up`.

---

### Step 2: Seed Both Databases + Run Benchmark

Navigate to the spike directory and run:

```powershell
cd spikes\MEM-3082
powershell -ExecutionPolicy Bypass -File .\check-and-capture.ps1
```

This script checks if data is already seeded, reseeds if needed, then runs all benchmarks.

**Alternative:** If you prefer docker exec and want to force a fresh seed:
```powershell
powershell -ExecutionPolicy Bypass -File .\benchmark.ps1
```

Expected output:

```
=== Neo4j Benchmarks ===
Q1 Full Traversal (1..5 hops): ~270 ms | paths=12 unique_nodes=12
Q2 Decision+Constraint Intersection: ~78 ms | rows=1
  cap=Claims Processing | decisions=Prioritize Claims Processing | constraints=PII Data Handling
Q3 Artifact Lineage: ~82 ms | paths=5 sources=Business Objectives Core Modernization Data Strategy
Q4 Depth-Limited (1..3 hops): ~64 ms | paths=12 unique_nodes=12

=== SPARQL Benchmarks ===
Q1 Full Traversal (property path): ~153 ms | results=12
Q2 Decision+Constraint Intersection: ~58 ms | rows=1
  cap=cap1 decision=dec1 constraint=con1
Q3 Artifact Lineage: ~82 ms | results=5
Q4 Depth-Limited (nested OPTIONAL): ~77 ms | rows=44

Results written to results/ folder.
   neo4j-summary.md | sparql-summary.md | kpi-summary.md
```

Results are written to:
- `results\neo4j-summary.md`
- `results\sparql-summary.md`
- `results\kpi-summary.md`

---

### Step 3: Neo4j Browser UI

Open **http://localhost:7474** in your browser.

Login with credentials from your `.env` file (NEO4J_USER / NEO4J_PASSWORD).

**Verify data is loaded:**

```cypher
MATCH (n) RETURN labels(n) AS type, count(n) AS count ORDER BY count DESC
```

Expected — 9 label types, 17 total nodes:

| type | count |
|---|---|
| Workstream | 5 |
| Capability | 4 |
| Constraint | 2 |
| Intent | 1 |
| Defaults | 1 |
| Format | 1 |
| Validation | 1 |
| Decision | 1 |
| Artifact | 1 |

**Q1 — See the full graph visually (run this first):**

```cypher
MATCH p=(intent:Intent {id: 'intent1'})-[*1..5]->(downstream)
RETURN p
```

You will see the full graph fan out from `intent1` with all nodes and edges.

**Q2 — Which capabilities have both a Decision and a Constraint:**

```cypher
MATCH (d:Decision)-[:APPLIES_TO]->(cap:Capability)<-[:CONSTRAINS]-(c:Constraint)
RETURN cap.name AS capability,
       COLLECT(DISTINCT d.decision) AS decisions,
       COLLECT(DISTINCT c.constraint) AS constraints
```

Expected: 1 row — Claims Processing with decision "Prioritize Claims Processing" and constraint "PII Data Handling".

**Q3 — Trace where the Artifact came from (lineage):**

```cypher
MATCH p=(artifact:Artifact {id: 'art1'})-[:DERIVED_FROM|INFLUENCED_BY|FORMATTED_BY*1..3]->(source)
RETURN p
```

Expected: 5 backward paths to workstreams (ws1, ws2, ws3), decision (dec1), and format (fmt1).

**Q4 — Depth-limited traversal (stop at 3 hops):**

```cypher
MATCH p=(intent:Intent {id: 'intent1'})-[*1..3]->(node)
RETURN p
```

Expected: 12 unique nodes within 3 hops.

**Bonus — PROFILE a query to see execution plan detail:**

```cypher
PROFILE MATCH p=(intent:Intent {id: 'intent1'})-[*1..5]->(downstream)
RETURN count(p)
```

Look for `DbHits`, `Rows`, and the `VarLengthExpand` operator in the execution plan tab.

---

### Step 4: Fuseki UI

Open directly in your browser:

```
http://localhost:3030/#/dataset/ds/query
```

> Note: The Fuseki home page (`http://localhost:3030`) may show a "Loading..." spinner — ignore it.
> Always use the direct query URL above.

**Verify data is loaded:**

```sparql
SELECT (COUNT(*) AS ?count) WHERE { ?s ?p ?o }
```

Expected: 82 triples.

**Q1 — Full traversal from intent1:**

```sparql
PREFIX ex: <http://example.com/>
SELECT DISTINCT ?downstream WHERE {
  ex:intent1 (ex:governedBy|ex:constrainedBy|ex:validatedBy|ex:decomposesInto
             |ex:includes|ex:appliesTo|ex:constrains
             |ex:derivedFrom|ex:influencedBy|ex:formattedBy)+ ?downstream .
}
```

Expected: 12 results. Note: SPARQL requires all property names listed explicitly — cannot use wildcard like Neo4j `[*1..5]`.

**Q2 — Decision + Constraint intersection:**

```sparql
PREFIX ex: <http://example.com/>
SELECT ?cap ?decision ?constraint WHERE {
  ?decision a ex:Decision .
  ?decision ex:appliesTo ?cap .
  ?constraint ex:constrains ?cap .
}
```

Expected: 1 row — cap1 / dec1 / con1.

**Q3 — Artifact lineage:**

```sparql
PREFIX ex: <http://example.com/>
SELECT ?source WHERE {
  ex:art1 (ex:derivedFrom|ex:influencedBy|ex:formattedBy)+ ?source .
}
```

Expected: 5 results (ws1, ws2, ws3, dec1, fmt1).

**Q4 — Depth-limited (3 hops via nested OPTIONAL):**

```sparql
PREFIX ex: <http://example.com/>
SELECT ?node1 ?node2 ?node3 WHERE {
  ex:intent1 ?p1 ?node1 .
  OPTIONAL { ?node1 ?p2 ?node2 .
    OPTIONAL { ?node2 ?p3 ?node3 } }
}
```

Expected: 44 rows. Compare this to Neo4j Q4's 12 clean unique nodes — SPARQL OPTIONAL generates
a cross-product of partial matches including null bindings, which requires post-processing.
This is the key ergonomics gap between the two systems.

---

### Step 5: View Benchmark Results

Open these files in VS Code or read via PowerShell:

```powershell
cd spikes\MEM-3082
type .\results\kpi-summary.md
type .\results\neo4j-summary.md
type .\results\sparql-summary.md
```

---

### Quick Reference

| What | Where | Credentials |
|---|---|---|
| Neo4j Browser | http://localhost:7474 | From .env file (NEO4J_USER / NEO4J_PASSWORD) |
| Fuseki Query UI | http://localhost:3030/#/dataset/ds/query | username: `admin` / password: from .env (FUSEKI_PASSWORD) |
| Run benchmark | `run-benchmark.ps1` in PowerShell | - |
| KPI results | `results\kpi-summary.md` | - |
| Neo4j detail | `results\neo4j-summary.md` | - |
| SPARQL detail | `results\sparql-summary.md` | - |

---

### Troubleshooting

**Neo4j returns no nodes:**
```cypher
MATCH (n) RETURN count(n)
```
If 0, the seed did not run. Re-run `check-and-capture.ps1` or `benchmark.ps1`.

**Fuseki returns 0 triples:**

Open http://localhost:3030/#/dataset/ds/query and run:
```sparql
SELECT * WHERE { ?s ?p ?o } LIMIT 10
```
If empty, re-run `check-and-capture.ps1` — it checks data and reseeds automatically.

**Fuseki home page shows "Loading..." indefinitely:**

Known UI quirk with `stain/jena-fuseki` image. Do not use the home page.
Go directly to: http://localhost:3030/#/dataset/ds/query

**Containers not starting:**
```bash
docker compose logs neo4j
docker compose logs fuseki
```

**Script path errors (Access denied to system32):**
Navigate to the spike directory first:
```powershell
cd spikes\MEM-3082
powershell -ExecutionPolicy Bypass -File .\check-and-capture.ps1
```

**Recommended approach:** Navigate to the spike directory first:
```powershell
cd spikes\MEM-3082
powershell -ExecutionPolicy Bypass -File .\run-benchmark.ps1
```

---

## Manual Testing Flow (Detailed)

### Phase 1: Verify Neo4j Seed

1. Open http://localhost:7474
2. Login with credentials from your `.env` file
3. Verify node count:
   ```cypher
   MATCH (n) RETURN labels(n) AS type, count(n) AS count;
   ```
   Expected: 17 nodes (1 Intent, 1 Defaults, 1 Format, 1 Validation, 5 Workstreams, 4 Capabilities, 1 Decision, 2 Constraints, 1 Artifact)

4. Verify relationships:
   ```cypher
   MATCH ()-[r]->() RETURN type(r) AS relationship, count(r) AS count;
   ```
   Expected: 24 relationships across 10 types

### Phase 2: Test Neo4j Queries

**Q1: Full Intent Traversal**
```cypher
MATCH p=(intent:Intent {id: 'intent1'})-[*1..5]->(downstream)
RETURN p;
```
**Expected:** Visual graph showing Intent connected to all reachable nodes

**Q2: Multi-Hop Decision + Constraint Analysis**
```cypher
MATCH (d:Decision)-[:APPLIES_TO]->(cap:Capability)<-[:CONSTRAINS]-(c:Constraint)
RETURN cap.name AS capability,
       COLLECT(DISTINCT d.decision) AS decisions,
       COLLECT(DISTINCT c.constraint) AS constraints;
```
**Expected:** Claims Processing with decision and constraint listed

**Q3: Artifact Lineage Trace**
```cypher
MATCH p=(artifact:Artifact {id: 'art1'})-[:DERIVED_FROM|INFLUENCED_BY|FORMATTED_BY*1..3]->(source)
RETURN p;
```
**Expected:** Artifact node connected backward to Workstreams, Decision, and Format

**Q4: Depth-Limited Traversal (3 hops)**
```cypher
MATCH p=(intent:Intent {id: 'intent1'})-[*1..3]->(node)
RETURN p;
```
**Expected:** Intent and all nodes reachable within 3 relationship hops

### Phase 3: Verify RDF Seed

1. Open http://localhost:3030/#/dataset/ds/query
2. Verify triple count:
   ```sparql
   SELECT (COUNT(*) AS ?count) WHERE { ?s ?p ?o }
   ```
   Expected: 82 triples

4. Verify node types:
   ```sparql
   PREFIX ex: <http://example.com/>
   SELECT ?type (COUNT(?s) AS ?count)
   WHERE { ?s a ?type }
   GROUP BY ?type
   ```

### Phase 4: Test SPARQL Queries

**Q1: Intent to All Downstream**
```sparql
PREFIX ex: <http://example.com/>
SELECT DISTINCT ?downstream WHERE {
  ex:intent1 (ex:governedBy|ex:constrainedBy|ex:validatedBy|ex:decomposesInto
             |ex:includes|ex:appliesTo|ex:constrains
             |ex:derivedFrom|ex:influencedBy|ex:formattedBy)+ ?downstream .
}
```
**Expected:** 12 URIs — all reachable resources from intent1

**Q2: Capabilities with Decisions and Constraints**
```sparql
PREFIX ex: <http://example.com/>
SELECT ?cap ?decision ?constraint WHERE {
  ?decision a ex:Decision .
  ?decision ex:appliesTo ?cap .
  ?constraint ex:constrains ?cap .
}
```
**Expected:** cap1 (Claims Processing) with dec1 and con1

**Q3: Artifact Lineage**
```sparql
PREFIX ex: <http://example.com/>
SELECT ?source WHERE {
  ex:art1 (ex:derivedFrom|ex:influencedBy|ex:formattedBy)+ ?source .
}
```
**Expected:** ws1, ws2, ws3, dec1, fmt1

**Q4: Depth-Limited (Simulated)**
```sparql
PREFIX ex: <http://example.com/>
SELECT ?node1 ?node2 ?node3 WHERE {
  ex:intent1 ?p1 ?node1 .
  OPTIONAL { ?node1 ?p2 ?node2 .
    OPTIONAL { ?node2 ?p3 ?node3 } }
}
```
**Expected:** 44 rows (includes partial matches with null bindings from OPTIONAL)

---

## Benchmark Interpretation

### Neo4j Profile Output

Look for in Neo4j Browser PROFILE tab:
- **Rows:** Number of result paths/nodes
- **DB Hits:** Database operations (lower = better)
- **Operator:** NodeByLabelScan, Expand(All), VarLengthExpand

**Good:** Low DB hits, efficient VarLengthExpand
**Bad:** High DB hits, multiple full scans

### SPARQL Timing

Look for:
- **Time (ms):** End-to-end request latency from PowerShell Stopwatch
- No operator-level detail available from Fuseki endpoint

---

## Expected Outcomes Summary

| Query | Neo4j (Cypher) | RDF (SPARQL) | Key Difference |
|---|---|---|---|
| Q1: Full Traversal | Single `[*1..5]` expression | Must list all 10 property names | Neo4j wildcards all rel types |
| Q2: Intersection | Direct pattern on shared node | Explicit join pattern | Similar complexity |
| Q3: Lineage | Union path `[:A\|B\|C*]` | `(ex:a\|ex:b\|ex:c)+` | Similar |
| Q4: Depth-Limited | Native `*1..3`, returns 12 nodes | Nested OPTIONAL, returns 44 rows | Ergonomics gap |

**Performance (observed 2026-04-09):** Neo4j is 45% faster on warm queries (32 ms vs 59 ms avg).
On cold/first query Neo4j is slower due to JVM plan compilation.
