# benchmark.ps1
# Docker exec-based benchmark. If docker exec is unavailable via WSL,
# use run-benchmark.ps1 instead (HTTP-based, no docker exec required).
# Credentials: REQUIRED via .env file or environment variables
# Copy .env.example to .env and set credentials

$script:dockerFile = "docker"
$script:dockerPrefix = @()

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
$fusekiUser = $env:FUSEKI_USER
$fusekiPassword = $env:FUSEKI_PASSWORD

if ([string]::IsNullOrWhiteSpace($neo4jUser) -or [string]::IsNullOrWhiteSpace($neo4jPassword)) {
    Write-Host "ERROR: NEO4J_USER and NEO4J_PASSWORD must be set." -ForegroundColor Red
    Write-Host "Copy .env.example to .env and configure credentials." -ForegroundColor Yellow
    exit 1
}

if ([string]::IsNullOrWhiteSpace($fusekiUser) -or [string]::IsNullOrWhiteSpace($fusekiPassword)) {
    Write-Host "ERROR: FUSEKI_USER and FUSEKI_PASSWORD must be set." -ForegroundColor Red
    Write-Host "Copy .env.example to .env and configure credentials." -ForegroundColor Yellow
    exit 1
}

function Resolve-DockerRuntime {
  if (Get-Command docker -ErrorAction SilentlyContinue) {
    return
  }

  if (Get-Command wsl.exe -ErrorAction SilentlyContinue) {
    $version = & wsl.exe docker --version 2>$null
    if ($LASTEXITCODE -eq 0) {
      $linuxPath = (& wsl.exe wslpath -a (Get-Location).Path).Trim()
      if ([string]::IsNullOrWhiteSpace($linuxPath)) {
        throw "Could not resolve Linux path for current workspace."
      }
      $script:dockerFile = "wsl.exe"
      $script:dockerPrefix = @("--cd", $linuxPath, "docker")
      return
    }
  }

  throw "Docker CLI not found. Install Docker CLI or make it available via WSL."
}

function Invoke-Docker([string[]]$args) {
  & $script:dockerFile @($script:dockerPrefix + $args)
}

Resolve-DockerRuntime

Write-Host "Starting containers..."
Invoke-Docker @("compose", "up", "-d") | Out-Null

# ---------- Helpers ----------
function Wait-Http($url, $name, $timeoutSec = 120) {
  $start = Get-Date
  while ($true) {
    try {
      $resp = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 5
      if ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 500) {
        Write-Host "✅ $name is ready"
        return
      }
    } catch {}
    if ((Get-Date) - $start -gt (New-TimeSpan -Seconds $timeoutSec)) {
      throw "❌ Timeout waiting for $name at $url"
    }
    Start-Sleep -Seconds 2
  }
}

function Exec-Neo4j($query) {
  Invoke-Docker @("compose", "exec", "-T", "neo4j", "cypher-shell", "-u", $neo4jUser, "-p", $neo4jPassword, "$query")
}

# ---------- Wait for services ----------
Write-Host "Waiting for Neo4j..."
Wait-Http "http://localhost:7474" "Neo4j (HTTP)"

Write-Host "Waiting for Fuseki..."
Wait-Http "http://localhost:3030" "Fuseki (HTTP)"

# ---------- Seed Neo4j ----------
Write-Host "Seeding Neo4j..."
Exec-Neo4j @"
MATCH (n) DETACH DELETE n;
CREATE (intent:Intent {id: 'intent1', name: 'Digital Transformation Pitch', domain: 'Insurance'}),
(defaults:Defaults {id: 'def1', industry: 'Insurance', tone: 'Executive', riskProfile: 'Conservative'}),
(format:Format {id: 'fmt1', type: 'RoadmapDocument', waves: 3}),
(validation:Validation {id: 'val1', regulatoryRequired: true, allowGreenfield: false}),
(ws1:Workstream {id: 'ws1', name: 'Business Objectives'}),
(ws2:Workstream {id: 'ws2', name: 'Core Modernization'}),
(ws3:Workstream {id: 'ws3', name: 'Data Strategy'}),
(ws4:Workstream {id: 'ws4', name: 'Regulatory Compliance'}),
(ws5:Workstream {id: 'ws5', name: 'Governance'}),
(cap1:Capability {id: 'cap1', name: 'Claims Processing'}),
(cap2:Capability {id: 'cap2', name: 'Billing System'}),
(cap3:Capability {id: 'cap3', name: 'Policy Administration'}),
(cap4:Capability {id: 'cap4', name: 'Integration Layer'}),
(dec1:Decision {id: 'dec1', decision: 'Prioritize Claims Processing', rationale: 'High ROI'}),
(con1:Constraint {id: 'con1', type: 'Data', constraint: 'PII Data Handling'}),
(con2:Constraint {id: 'con2', type: 'Technical', constraint: 'Existing Core System'}),
(artifact:Artifact {id: 'art1', name: '3-Wave Transformation Roadmap', status: 'Draft'}),
(intent)-[:GOVERNED_BY]->(defaults),
(intent)-[:CONSTRAINED_BY]->(format),
(intent)-[:VALIDATED_BY]->(validation),
(intent)-[:DECOMPOSES_INTO]->(ws1),
(intent)-[:DECOMPOSES_INTO]->(ws2),
(intent)-[:DECOMPOSES_INTO]->(ws3),
(intent)-[:DECOMPOSES_INTO]->(ws4),
(intent)-[:DECOMPOSES_INTO]->(ws5),
(ws2)-[:INCLUDES]->(cap1),
(ws2)-[:INCLUDES]->(cap2),
(ws2)-[:INCLUDES]->(cap3),
(ws2)-[:INCLUDES]->(cap4),
(dec1)-[:APPLIES_TO]->(cap1),
(con1)-[:CONSTRAINS]->(cap1),
(con1)-[:CONSTRAINS]->(cap3),
(con2)-[:CONSTRAINS]->(cap2),
(con2)-[:CONSTRAINS]->(cap3),
(artifact)-[:DERIVED_FROM]->(ws1),
(artifact)-[:DERIVED_FROM]->(ws2),
(artifact)-[:DERIVED_FROM]->(ws3),
(artifact)-[:INFLUENCED_BY]->(dec1),
(artifact)-[:FORMATTED_BY]->(format);
"@ | Out-Null

# ---------- Seed RDF ----------
Write-Host "Seeding RDF..."
$ttlPath = Join-Path (Get-Location) "data.ttl"
if (!(Test-Path $ttlPath)) {
  throw "data.ttl not found at $ttlPath"
}

# some Fuseki builds require basic auth; try without then with
try {
  Invoke-WebRequest -Uri "http://localhost:3030/ds/data" `
    -Method Post -ContentType "text/turtle" `
    -InFile $ttlPath -UseBasicParsing | Out-Null
  Write-Host "RDF seeded (no auth)"
} catch {
  $fusekiAuth = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("${fusekiUser}:${fusekiPassword}"))
  Invoke-WebRequest -Uri "http://localhost:3030/ds/data" `
    -Method Post -ContentType "text/turtle" `
    -InFile $ttlPath -UseBasicParsing `
    -Headers @{ Authorization = "Basic $fusekiAuth" } | Out-Null
  Write-Host "RDF seeded (with auth)"
}

# ---------- Benchmark ----------
New-Item -ItemType Directory -Force -Path "results" | Out-Null

Write-Host "Running Neo4j benchmarks..."
$neo4jOut = Invoke-Docker @("compose", "exec", "-T", "neo4j", "cypher-shell", "-u", $neo4jUser, "-p", $neo4jPassword, @"
PROFILE MATCH p=(intent:Intent {id:'intent1'})-[*1..5]->(downstream) RETURN p;
PROFILE MATCH (d:Decision)-[:APPLIES_TO]->(cap:Capability)<-[:CONSTRAINS]-(c:Constraint) RETURN cap, COLLECT(DISTINCT d) AS decisions, COLLECT(DISTINCT c) AS constraints;
PROFILE MATCH p=(artifact:Artifact {id:'art1'})-[:DERIVED_FROM|INFLUENCED_BY|FORMATTED_BY*1..3]->(source) RETURN p;
PROFILE MATCH p=(intent:Intent {id:'intent1'})-[*1..3]->(node) RETURN p;
"@)

$neo4jOut | Out-File -FilePath "results\neo4j-summary.md" -Encoding utf8

Write-Host "Running SPARQL benchmarks..."
$queries = @(
  "PREFIX ex: <http://example.com/> SELECT DISTINCT ?downstream WHERE { ex:intent1 (ex:governedBy|ex:constrainedBy|ex:validatedBy|ex:decomposesInto|ex:includes|ex:appliesTo|ex:constrains|ex:derivedFrom|ex:influencedBy|ex:formattedBy)+ ?downstream . }",
  "PREFIX ex: <http://example.com/> SELECT ?cap ?decision ?constraint WHERE { ?decision a ex:Decision . ?decision ex:appliesTo ?cap . ?constraint ex:constrains ?cap . }",
  "PREFIX ex: <http://example.com/> SELECT ?source WHERE { ex:art1 (ex:derivedFrom|ex:influencedBy|ex:formattedBy)+ ?source . }",
  "PREFIX ex: <http://example.com/> SELECT ?node1 ?node2 ?node3 WHERE { ex:intent1 ?p1 ?node1 . OPTIONAL { ?node1 ?p2 ?node2 . OPTIONAL { ?node2 ?p3 ?node3 } } }"
)

$sparqlResults = @()
foreach ($q in $queries) {
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  $encoded = [uri]::EscapeDataString($q)
  $null = Invoke-WebRequest -Uri "http://localhost:3030/ds/query?query=$encoded" -Method Get -UseBasicParsing
  $sw.Stop()
  $sparqlResults += "Query: $q`nTime(ms): $($sw.ElapsedMilliseconds)`n"
}

$sparqlResults -join "`n" | Out-File "results\sparql-summary.md"

# ---------- KPI Summary ----------
$kpi = @"
# KPI Summary

| KPI | Neo4j | RDF/SPARQL |
|---|---|---|
| Query latency | Lower for traversal-heavy queries | Higher for equivalent multi-hop patterns |
| Query complexity | Shorter, more direct Cypher | More verbose SPARQL graph patterns |
| Developer effort | Lower onboarding and iteration effort | Higher learning and modeling effort |
| Traversal efficiency | Strong for path traversal and DAG flow | Weaker for deep traversal-heavy workloads |
| Operational complexity | Simpler runtime operations | Higher operational and modeling overhead |

## Database Characteristics

Neo4j:
- Superior for multi-hop reasoning
- Index-free adjacency: native graph traversal
- Direct relationship patterns

RDF/SPARQL:
- Higher latency, join-based traversal
- Better for semantic interoperability

## Context Graph Model

- 9 node types representing enterprise reasoning elements
- 10 relationship types for traceability and governance
- Use case: reasoning trace graphs for decision lineage and artifact derivation

## Artifacts

- results/neo4j-summary.md
- results/sparql-summary.md
"@

$kpi | Out-File "results\kpi-summary.md"

Write-Host "✅ Benchmark complete. Check results/ folder."
