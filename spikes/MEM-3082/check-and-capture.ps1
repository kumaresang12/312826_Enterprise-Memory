# check-and-capture.ps1
# Checks both databases, reseeds if needed, runs all queries, saves results
# Credentials: REQUIRED via .env file or environment variables
# Copy .env.example to .env and set credentials before running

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

$neo4jUrl = 'http://localhost:7474/db/neo4j/tx/commit'
$fusekiUrl = 'http://localhost:3030/ds/query'
$credentials = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("${neo4jUser}:${neo4jPassword}"))
$auth = "Basic $credentials"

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

# ---- Check / Reseed Neo4j ----
Write-Host "`nChecking Neo4j..." -ForegroundColor Yellow
$check = Invoke-Neo4j 'MATCH (n) RETURN count(n) AS total'
$nodeCount = $check.data.results[0].data[0].row[0]
Write-Host "  Nodes found: $nodeCount"

if ($nodeCount -lt 17) {
    Write-Host "  Reseeding Neo4j..." -ForegroundColor Yellow
    $seed = "MATCH (n) DETACH DELETE n;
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
(intent)-[:GOVERNED_BY]->(defaults),(intent)-[:CONSTRAINED_BY]->(format),(intent)-[:VALIDATED_BY]->(validation),
(intent)-[:DECOMPOSES_INTO]->(ws1),(intent)-[:DECOMPOSES_INTO]->(ws2),(intent)-[:DECOMPOSES_INTO]->(ws3),
(intent)-[:DECOMPOSES_INTO]->(ws4),(intent)-[:DECOMPOSES_INTO]->(ws5),
(ws2)-[:INCLUDES]->(cap1),(ws2)-[:INCLUDES]->(cap2),(ws2)-[:INCLUDES]->(cap3),(ws2)-[:INCLUDES]->(cap4),
(dec1)-[:APPLIES_TO]->(cap1),(con1)-[:CONSTRAINS]->(cap1),(con1)-[:CONSTRAINS]->(cap3),
(con2)-[:CONSTRAINS]->(cap2),(con2)-[:CONSTRAINS]->(cap3),
(artifact)-[:DERIVED_FROM]->(ws1),(artifact)-[:DERIVED_FROM]->(ws2),(artifact)-[:DERIVED_FROM]->(ws3),
(artifact)-[:INFLUENCED_BY]->(dec1),(artifact)-[:FORMATTED_BY]->(format)"
    Invoke-Neo4j $seed | Out-Null
    Write-Host "  Neo4j reseeded." -ForegroundColor Green
} else {
    Write-Host "  Neo4j OK - $nodeCount nodes present." -ForegroundColor Green
}

# ---- Check / Reseed Fuseki ----
Write-Host "`nChecking Fuseki..." -ForegroundColor Yellow
$tripleCheck = Invoke-Sparql 'SELECT (COUNT(*) AS ?count) WHERE { ?s ?p ?o }'
$tripleCount = $tripleCheck.data.results.bindings[0].count.value
Write-Host "  Triples found: $tripleCount"

if ([int]$tripleCount -lt 10) {
    Write-Host "  Reseeding Fuseki from data.ttl..." -ForegroundColor Yellow
    $ttlPath = Join-Path $PSScriptRoot 'data.ttl'
    try {
        Invoke-WebRequest -Uri 'http://localhost:3030/ds/data' -Method Post `
            -ContentType 'text/turtle' -InFile $ttlPath -UseBasicParsing | Out-Null
        Write-Host "  Fuseki reseeded (no auth)." -ForegroundColor Green
    } catch {
        $fusekiUser = $env:FUSEKI_USER
        $fusekiPassword = $env:FUSEKI_PASSWORD
        
        if ([string]::IsNullOrWhiteSpace($fusekiUser) -or [string]::IsNullOrWhiteSpace($fusekiPassword)) {
            Write-Host "  ERROR: Fuseki requires authentication but FUSEKI_USER/FUSEKI_PASSWORD not set." -ForegroundColor Red
            Write-Host "  Set credentials in .env file." -ForegroundColor Yellow
            exit 1
        }
        
        $fusekiAuth = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("${fusekiUser}:${fusekiPassword}"))
        Invoke-WebRequest -Uri 'http://localhost:3030/ds/data' -Method Post `
            -ContentType 'text/turtle' -InFile $ttlPath -UseBasicParsing `
            -Headers @{ Authorization = "Basic $fusekiAuth" } | Out-Null
        Write-Host "  Fuseki reseeded (with auth)." -ForegroundColor Green
    }
} else {
    Write-Host "  Fuseki OK - $tripleCount triples present." -ForegroundColor Green
}

# ---- Define all queries ----
$queries = @(
    @{
        id = 'Q1'
        title = 'Full Traversal from Intent (1 to 5 hops)'
        purpose = 'Expand the full reasoning graph from intent1 to all reachable downstream nodes'
        cypher = "MATCH p=(intent:Intent {id: 'intent1'})-[*1..5]->(downstream)
RETURN DISTINCT downstream.id AS node_id, labels(downstream)[0] AS node_type, downstream.name AS name
ORDER BY node_type, name"
        sparql = @'
PREFIX ex: <http://example.com/>
SELECT DISTINCT ?node ?type ?name WHERE {
  ex:intent1 (ex:governedBy|ex:constrainedBy|ex:validatedBy|ex:decomposesInto
             |ex:includes|ex:appliesTo|ex:constrains
             |ex:derivedFrom|ex:influencedBy|ex:formattedBy)+ ?node .
  ?node a ?type .
  OPTIONAL { ?node ex:name ?name }
}
ORDER BY ?type ?name
'@
    },
    @{
        id = 'Q2'
        title = 'Capabilities with Both Decision and Constraint (Intersection)'
        purpose = 'Find capabilities that are both high-priority (targeted by decision) and high-complexity (limited by constraint)'
        cypher = "MATCH (d:Decision)-[:APPLIES_TO]->(cap:Capability)<-[:CONSTRAINS]-(c:Constraint)
RETURN cap.name AS capability, cap.id AS cap_id,
       collect(DISTINCT d.decision) AS decisions,
       collect(DISTINCT c.constraint) AS constraints"
        sparql = @'
PREFIX ex: <http://example.com/>
SELECT ?cap_id ?decision_text ?constraint_text WHERE {
  ?decision a ex:Decision .
  ?decision ex:appliesTo ?cap .
  ?decision ex:decision ?decision_text .
  ?constraint ex:constrains ?cap .
  ?constraint ex:constraint ?constraint_text .
  ?cap ex:id ?cap_id .
}
'@
    },
    @{
        id = 'Q3'
        title = 'Artifact Lineage - Full Provenance Trace'
        purpose = 'Trace backward from the artifact to understand what workstreams, decisions, and formats shaped it'
        cypher = "MATCH (artifact:Artifact {id: 'art1'})-[r:DERIVED_FROM|INFLUENCED_BY|FORMATTED_BY]->(source)
RETURN type(r) AS relationship, source.id AS source_id, labels(source)[0] AS source_type, source.name AS source_name
ORDER BY relationship"
        sparql = @'
PREFIX ex: <http://example.com/>
SELECT ?relationship ?source_id ?source_name WHERE {
  ex:art1 ?rel ?source .
  FILTER(?rel IN (ex:derivedFrom, ex:influencedBy, ex:formattedBy))
  ?source ex:id ?source_id .
  OPTIONAL { ?source ex:name ?source_name }
  BIND(STRAFTER(STR(?rel), 'http://example.com/') AS ?relationship)
}
ORDER BY ?relationship
'@
    },
    @{
        id = 'Q4'
        title = 'Depth-Limited Traversal (max 3 hops)'
        purpose = 'Show all nodes reachable within 3 hops from intent1 - used in production to prevent query explosion'
        cypher = "MATCH p=(intent:Intent {id: 'intent1'})-[*1..3]->(node)
RETURN DISTINCT node.id AS node_id, labels(node)[0] AS node_type, node.name AS name
ORDER BY node_type, name"
        sparql = @'
PREFIX ex: <http://example.com/>
SELECT DISTINCT ?node1_id ?node2_id ?node3_id WHERE {
  ex:intent1 ?p1 ?node1 .
  ?node1 ex:id ?node1_id .
  OPTIONAL {
    ?node1 ?p2 ?node2 .
    FILTER(isIRI(?node2))
    ?node2 ex:id ?node2_id .
    OPTIONAL {
      ?node2 ?p3 ?node3 .
      FILTER(isIRI(?node3))
      ?node3 ex:id ?node3_id .
    }
  }
}
ORDER BY ?node1_id ?node2_id ?node3_id
'@
    },
    @{
        id = 'Q5'
        title = 'All Constraints per Capability'
        purpose = 'Show which constraints apply to which capabilities - risk analysis view'
        cypher = "MATCH (c:Constraint)-[:CONSTRAINS]->(cap:Capability)
RETURN cap.name AS capability, cap.id AS cap_id,
       c.type AS constraint_type, c.constraint AS constraint_detail
ORDER BY cap.name"
        sparql = @'
PREFIX ex: <http://example.com/>
SELECT ?cap_name ?constraint_type ?constraint_detail WHERE {
  ?constraint ex:constrains ?cap .
  ?cap ex:name ?cap_name .
  ?constraint ex:type ?constraint_type .
  ?constraint ex:constraint ?constraint_detail .
}
ORDER BY ?cap_name
'@
    },
    @{
        id = 'Q6'
        title = 'Node Count by Type'
        purpose = 'Verify the graph is fully seeded - shows all node types and counts'
        cypher = 'MATCH (n) RETURN labels(n)[0] AS node_type, count(n) AS count ORDER BY count DESC'
        sparql = @'
PREFIX ex: <http://example.com/>
SELECT ?type (COUNT(?s) AS ?count) WHERE {
  ?s a ?type .
}
GROUP BY ?type
ORDER BY DESC(?count)
'@
    }
)

# ---- Run all queries and collect results ----
$allResults = @()

foreach ($q in $queries) {
    Write-Host "`n--- $($q.id): $($q.title) ---" -ForegroundColor Cyan

    # Neo4j
    $nr = Invoke-Neo4j $q.cypher
    $nrows = $nr.data.results[0].data
    $ncols = $nr.data.results[0].columns
    Write-Host "  Neo4j: $($nr.ms) ms | $($nrows.Count) row(s)"
    foreach ($row in $nrows) {
        $line = "    "
        for ($i = 0; $i -lt $ncols.Count; $i++) {
            $line += "$($ncols[$i])=$($row.row[$i])  "
        }
        Write-Host $line
    }

    # SPARQL
    $sr = Invoke-Sparql $q.sparql
    $sbindings = $sr.data.results.bindings
    Write-Host "  SPARQL: $($sr.ms) ms | $($sbindings.Count) row(s)"
    foreach ($b in $sbindings) {
        $line = "    "
        foreach ($key in $b.PSObject.Properties.Name) {
            $line += "$key=$($b.$key.value)  "
        }
        Write-Host $line
    }

    $allResults += @{
        query   = $q
        neo4j   = @{ ms = $nr.ms; cols = $ncols; rows = $nrows }
        sparql  = @{ ms = $sr.ms; bindings = $sbindings }
    }
}

# ---- Write combined results file ----
$date = Get-Date -Format 'yyyy-MM-dd HH:mm'
$md = "# Query Results - Neo4j vs SPARQL`n"
$md += "**Run date:** $date  `n"
$md += "**Dataset:** Context Graph - 17 nodes, 24 relationships, 82 RDF triples`n`n---`n`n"

foreach ($res in $allResults) {
    $q = $res.query
    $nr = $res.neo4j
    $sr = $res.sparql

    $md += "## $($q.id): $($q.title)`n`n"
    $md += "**Purpose:** $($q.purpose)`n`n"

    # Cypher query
    $md += "### Cypher (Neo4j)`n`n"
    $md += '```cypher' + "`n$($q.cypher)`n" + '```' + "`n`n"
    $md += "**Time:** $($nr.ms) ms | **Rows returned:** $($nr.rows.Count)`n`n"

    if ($nr.rows.Count -gt 0) {
        # Header
        $header = "| " + ($nr.cols -join " | ") + " |"
        $divider = "| " + (($nr.cols | ForEach-Object { "---" }) -join " | ") + " |"
        $md += "$header`n$divider`n"
        foreach ($row in $nr.rows) {
            $cells = for ($i = 0; $i -lt $nr.cols.Count; $i++) {
                $v = $row.row[$i]
                if ($v -is [System.Array]) { $v -join ", " } else { "$v" }
            }
            $md += "| " + ($cells -join " | ") + " |`n"
        }
        $md += "`n"
    } else {
        $md += "_No rows returned._`n`n"
    }

    # SPARQL query
    $md += "### SPARQL (Fuseki)`n`n"
    $md += '```sparql' + "`n$($q.sparql.Trim())`n" + '```' + "`n`n"
    $md += "**Time:** $($sr.ms) ms | **Rows returned:** $($sr.bindings.Count)`n`n"

    if ($sr.bindings.Count -gt 0) {
        $sparqlCols = $sr.bindings[0].PSObject.Properties.Name
        $header = "| " + ($sparqlCols -join " | ") + " |"
        $divider = "| " + (($sparqlCols | ForEach-Object { "---" }) -join " | ") + " |"
        $md += "$header`n$divider`n"
        foreach ($b in $sr.bindings) {
            $cells = $sparqlCols | ForEach-Object {
                $val = $b.$_.value
                if ($val -match '^http://example.com/') { $val -replace '^http://example.com/', 'ex:' }
                else { $val }
            }
            $md += "| " + ($cells -join " | ") + " |`n"
        }
        $md += "`n"
    } else {
        $md += "_No rows returned._`n`n"
    }

    $md += "---`n`n"
}

$outPath = Join-Path $PSScriptRoot 'results\query-results.md'
New-Item -ItemType Directory -Force -Path (Join-Path $PSScriptRoot 'results') | Out-Null
$md | Out-File $outPath -Encoding utf8
Write-Host "`n Results saved to: results\query-results.md" -ForegroundColor Green
