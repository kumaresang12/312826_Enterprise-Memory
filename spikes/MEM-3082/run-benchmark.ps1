# run-benchmark.ps1 — HTTP-based benchmark (no docker exec required)
# Credentials: REQUIRED via .env file or environment variables
# Copy .env.example to .env and set NEO4J_USER and NEO4J_PASSWORD

# Load .env file if it exists
$envFile = Join-Path $PSScriptRoot '.env'
if (Test-Path $envFile) {
    Get-Content $envFile | ForEach-Object {
        if ($_ -match '^\s*([^=]+)=(.*)$') {
            [Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim(), 'Process')
        }
    }
}

# Validate required credentials
$neo4jUser = $env:NEO4J_USER
$neo4jPassword = $env:NEO4J_PASSWORD

if ([string]::IsNullOrWhiteSpace($neo4jUser) -or [string]::IsNullOrWhiteSpace($neo4jPassword)) {
    Write-Host "ERROR: NEO4J_USER and NEO4J_PASSWORD must be set." -ForegroundColor Red
    Write-Host "Copy .env.example to .env and configure credentials." -ForegroundColor Yellow
    exit 1
}
$credentials = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("${neo4jUser}:${neo4jPassword}"))
$auth = "Basic $credentials"

$neo4jUrl = 'http://localhost:7474/db/neo4j/tx/commit'
$fusekiUrl = 'http://localhost:3030/ds/query'

function Invoke-Neo4j($cypher) {
    $payload = @{ statements = @(@{ statement = $cypher }) } | ConvertTo-Json -Depth 5
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $resp = Invoke-WebRequest -Uri $neo4jUrl -Method Post -ContentType 'application/json' `
        -Headers @{ Authorization = $auth } -Body $payload -UseBasicParsing
    $sw.Stop()
    $data = $resp.Content | ConvertFrom-Json
    return @{ ms = $sw.ElapsedMilliseconds; data = $data }
}

function Invoke-Sparql($sparql) {
    $encoded = [uri]::EscapeDataString($sparql)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $resp = Invoke-WebRequest -Uri "$fusekiUrl`?query=$encoded" -Method Get `
        -Headers @{ Accept = 'application/sparql-results+json' } -UseBasicParsing
    $sw.Stop()
    $content = if ($resp.Content -is [byte[]]) {
        [System.Text.Encoding]::UTF8.GetString($resp.Content)
    } else { $resp.Content }
    $data = $content | ConvertFrom-Json
    return @{ ms = $sw.ElapsedMilliseconds; data = $data }
}

# ---------- Neo4j Queries ----------

$neoQ1 = @'
MATCH p=(intent:Intent {id: 'intent1'})-[*1..5]->(downstream)
RETURN count(p) AS paths, count(DISTINCT downstream) AS unique_nodes
'@

$neoQ2 = @'
MATCH (d:Decision)-[:APPLIES_TO]->(cap:Capability)<-[:CONSTRAINS]-(c:Constraint)
RETURN cap.name AS capability,
       collect(DISTINCT d.decision) AS decisions,
       collect(DISTINCT c.constraint) AS constraints
'@

$neoQ3 = @'
MATCH p=(artifact:Artifact {id: 'art1'})-[:DERIVED_FROM|INFLUENCED_BY|FORMATTED_BY*1..3]->(source)
RETURN count(p) AS paths, collect(DISTINCT source.name) AS sources
'@

$neoQ4 = @'
MATCH p=(intent:Intent {id: 'intent1'})-[*1..3]->(node)
RETURN count(p) AS paths, count(DISTINCT node) AS unique_nodes
'@

Write-Host "`n=== Neo4j Benchmarks ===" -ForegroundColor Cyan

$r1 = Invoke-Neo4j $neoQ1
$r1rows = $r1.data.results[0].data[0].row
Write-Host "Q1 Full Traversal (1..5 hops): $($r1.ms) ms | paths=$($r1rows[0]) unique_nodes=$($r1rows[1])"

$r2 = Invoke-Neo4j $neoQ2
$r2rows = $r2.data.results[0].data
Write-Host "Q2 Decision+Constraint Intersection: $($r2.ms) ms | rows=$($r2rows.Count)"
foreach ($row in $r2rows) {
    Write-Host "  cap=$($row.row[0]) | decisions=$($row.row[1]) | constraints=$($row.row[2])"
}

$r3 = Invoke-Neo4j $neoQ3
$r3rows = $r3.data.results[0].data[0].row
Write-Host "Q3 Artifact Lineage: $($r3.ms) ms | paths=$($r3rows[0]) sources=$($r3rows[1])"

$r4 = Invoke-Neo4j $neoQ4
$r4rows = $r4.data.results[0].data[0].row
Write-Host "Q4 Depth-Limited (1..3 hops): $($r4.ms) ms | paths=$($r4rows[0]) unique_nodes=$($r4rows[1])"

# ---------- SPARQL Queries ----------

$sparqlQ1 = @'
PREFIX ex: <http://example.com/>
SELECT DISTINCT ?downstream WHERE {
  ex:intent1 (ex:governedBy|ex:constrainedBy|ex:validatedBy|ex:decomposesInto|ex:includes|ex:appliesTo|ex:constrains|ex:derivedFrom|ex:influencedBy|ex:formattedBy)+ ?downstream .
}
'@

$sparqlQ2 = @'
PREFIX ex: <http://example.com/>
SELECT ?cap ?decision ?constraint WHERE {
  ?decision a ex:Decision .
  ?decision ex:appliesTo ?cap .
  ?constraint ex:constrains ?cap .
}
'@

$sparqlQ3 = @'
PREFIX ex: <http://example.com/>
SELECT ?source WHERE {
  ex:art1 (ex:derivedFrom|ex:influencedBy|ex:formattedBy)+ ?source .
}
'@

$sparqlQ4 = @'
PREFIX ex: <http://example.com/>
SELECT ?node1 ?node2 ?node3 WHERE {
  ex:intent1 ?p1 ?node1 .
  OPTIONAL { ?node1 ?p2 ?node2 .
    OPTIONAL { ?node2 ?p3 ?node3 } }
}
'@

Write-Host "`n=== SPARQL Benchmarks ===" -ForegroundColor Cyan

$s1 = Invoke-Sparql $sparqlQ1
$s1count = $s1.data.results.bindings.Count
Write-Host "Q1 Full Traversal (property path): $($s1.ms) ms | results=$s1count"

$s2 = Invoke-Sparql $sparqlQ2
$s2count = $s2.data.results.bindings.Count
Write-Host "Q2 Decision+Constraint Intersection: $($s2.ms) ms | rows=$s2count"
foreach ($b in $s2.data.results.bindings) {
    Write-Host "  cap=$($b.cap.value.Split('/')[-1]) decision=$($b.decision.value.Split('/')[-1]) constraint=$($b.constraint.value.Split('/')[-1])"
}

$s3 = Invoke-Sparql $sparqlQ3
$s3count = $s3.data.results.bindings.Count
Write-Host "Q3 Artifact Lineage: $($s3.ms) ms | results=$s3count"

$s4 = Invoke-Sparql $sparqlQ4
$s4count = $s4.data.results.bindings.Count
Write-Host "Q4 Depth-Limited (nested OPTIONAL): $($s4.ms) ms | rows=$s4count"

# ---------- Write Results ----------

New-Item -ItemType Directory -Force -Path "$PSScriptRoot\results" | Out-Null

# Neo4j summary
$neo4jMd = @"
# Neo4j Benchmark Results — $(Get-Date -Format 'yyyy-MM-dd')

## Environment
- Model: Context Graph (17 nodes, 24 relationships, 10 rel types)
- Transport: HTTP API (port 7474)
- Auth: Configured via environment variables

## Query Results

| Query | Description | Time (ms) | Result |
|---|---|---|---|
| Q1 | Full traversal intent1 → downstream (1..5 hops) | $($r1.ms) | paths=$($r1rows[0]) unique_nodes=$($r1rows[1]) |
| Q2 | Decision ∩ Constraint intersection on Capabilities | $($r2.ms) | $($r2rows.Count) capability row(s) |
| Q3 | Artifact lineage trace (DERIVED_FROM/INFLUENCED_BY/FORMATTED_BY) | $($r3.ms) | paths=$($r3rows[0]) |
| Q4 | Depth-limited traversal (1..3 hops) | $($r4.ms) | paths=$($r4rows[0]) unique_nodes=$($r4rows[1]) |

## Q2 Detail — Capabilities with Decisions and Constraints

$(foreach ($row in $r2rows) { "- **$($row.row[0])**: decisions=$($row.row[1] -join ', ') | constraints=$($row.row[2] -join ', ')`n" })

## Notes

- HTTP API used (docker exec not required)
- Latency includes HTTP round-trip overhead — raw Cypher execution is faster
- PROFILE operator stats require cypher-shell; use Neo4j Browser for EXPLAIN/PROFILE details
"@

$neo4jMd | Out-File "$PSScriptRoot\results\neo4j-summary.md" -Encoding utf8

# SPARQL summary
$sparqlMd = @"
# SPARQL Benchmark Results — $(Get-Date -Format 'yyyy-MM-dd')

## Environment
- Store: Apache Jena Fuseki (in-memory, port 3030)
- Dataset: /ds
- Transport: HTTP SPARQL endpoint

## Query Results

| Query | Description | Time (ms) | Results |
|---|---|---|---|
| Q1 | Full traversal from intent1 (explicit property path) | $($s1.ms) | $s1count bindings |
| Q2 | Decision ∩ Constraint on Capabilities | $($s2.ms) | $s2count rows |
| Q3 | Artifact lineage (derivedFrom/influencedBy/formattedBy) | $($s3.ms) | $s3count bindings |
| Q4 | Depth-limited 3 hops (nested OPTIONAL) | $($s4.ms) | $s4count rows |

## Q1 Note

SPARQL property paths cannot use variables (e.g. ?p1|?p2) as path steps — this is invalid syntax.
Fixed query uses explicit named properties joined with | alternation operator.

## Q2 Detail

$(foreach ($b in $s2.data.results.bindings) { "- cap=$($b.cap.value.Split('/')[-1]) | decision=$($b.decision.value.Split('/')[-1]) | constraint=$($b.constraint.value.Split('/')[-1])`n" })
"@

$sparqlMd | Out-File "$PSScriptRoot\results\sparql-summary.md" -Encoding utf8

# KPI summary
$avgNeo = [math]::Round(($r1.ms + $r2.ms + $r3.ms + $r4.ms) / 4)
$avgSparql = [math]::Round(($s1.ms + $s2.ms + $s3.ms + $s4.ms) / 4)

$kpiMd = @"
# KPI Summary — $(Get-Date -Format 'yyyy-MM-dd')

## Benchmark Metrics (Context Graph Model, 17 nodes)

| Query | Neo4j (ms) | SPARQL (ms) | Neo4j Result | SPARQL Result |
|---|---|---|---|---|
| Q1: Full traversal (1..5 hops) | $($r1.ms) | $($s1.ms) | $($r1rows[1]) unique nodes | $s1count bindings |
| Q2: Decision ∩ Constraint | $($r2.ms) | $($s2.ms) | $($r2rows.Count) row(s) | $s2count rows |
| Q3: Artifact lineage | $($r3.ms) | $($s3.ms) | $($r3rows[0]) paths | $s3count bindings |
| Q4: Depth-limited (3 hops) | $($r4.ms) | $($s4.ms) | $($r4rows[1]) unique nodes | $s4count rows |
| **Average** | **$avgNeo** | **$avgSparql** | | |

## KPI Comparison

| KPI | Neo4j | RDF/SPARQL |
|---|---|---|
| Query latency (avg) | ${avgNeo} ms | ${avgSparql} ms |
| Query complexity | Shorter — native path syntax | More verbose — explicit property list or nested OPTIONAL |
| Developer effort | Lower — intuitive Cypher | Higher — RDF mental model + SPARQL syntax |
| Traversal efficiency | Index-free adjacency, native multi-hop | Join-based, property path workarounds |
| Execution diagnostics | Full operator tree via PROFILE | Black-box endpoint latency only |
| Operational complexity | Single service | SPARQL endpoint + dataset config |

## Cost Analysis

| Tier | Neo4j | RDF/SPARQL |
|---|---|---|
| Self-hosted | Free (Community Edition) | Free (Apache Jena Fuseki) |
| Free cloud | AuraDB Free — 200K nodes | None |
| Entry cloud | AuraDB Pro ~\$65/mo | AWS Neptune ~\$73/mo |
| Enterprise | \$30K–\$100K+/yr (negotiated) | Stardog/GraphDB — similar range |

## Decision

For **Journey Builder DAG traversal, decision lineage, and artifact derivation**:
→ **Neo4j recommended** — shorter queries, native multi-hop, lower developer and operational cost.

For **semantic interoperability, W3C ontology integration, or inference**:
→ **RDF/SPARQL preferred** — standards-based, plugs into OWL/RDFS ecosystems.
"@

$kpiMd | Out-File "$PSScriptRoot\results\kpi-summary.md" -Encoding utf8

Write-Host "`n✅ Results written to results/ folder." -ForegroundColor Green
Write-Host "   neo4j-summary.md | sparql-summary.md | kpi-summary.md"
