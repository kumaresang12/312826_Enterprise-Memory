# run-sparql.ps1 — Run all SPARQL queries and print clean results

$fusekiUrl = 'http://localhost:3030/ds/query'

function Invoke-Sparql($label, $sparql) {
    $encoded = [uri]::EscapeDataString($sparql)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        $resp = Invoke-WebRequest -Uri "$fusekiUrl`?query=$encoded" -Method Get `
            -Headers @{ Accept = 'application/sparql-results+json' } -UseBasicParsing
        $sw.Stop()
        $content = if ($resp.Content -is [byte[]]) {
            [System.Text.Encoding]::UTF8.GetString($resp.Content)
        } else { $resp.Content }
        $data = $content | ConvertFrom-Json
        $bindings = $data.results.bindings
        $vars = $data.head.vars

        Write-Host "`n============================================" -ForegroundColor Cyan
        Write-Host " $label" -ForegroundColor Cyan
        Write-Host "============================================" -ForegroundColor Cyan
        Write-Host " Time: $($sw.ElapsedMilliseconds) ms  |  Rows: $($bindings.Count)"
        Write-Host "--------------------------------------------"

        if ($bindings.Count -eq 0) {
            Write-Host " (no results - dataset may be empty, reseed first)"
        } else {
            # Print header
            $header = ($vars | ForEach-Object { $_.PadRight(28) }) -join ""
            Write-Host (" " + $header) -ForegroundColor Yellow
            Write-Host (" " + ("-" * ($vars.Count * 29)))
            # Print rows
            foreach ($b in $bindings) {
                $row = ($vars | ForEach-Object {
                    $val = if ($b.$_) {
                        $b.$_.value -replace '^http://example\.com/', 'ex:' `
                                    -replace '^http://www\.w3\.org/1999/02/22-rdf-syntax-ns#type', 'rdf:type'
                    } else { "" }
                    $val.PadRight(28)
                }) -join ""
                Write-Host (" " + $row)
            }
        }
    } catch {
        Write-Host "`n $label - ERROR: $_" -ForegroundColor Red
    }
}

# Q1
Invoke-Sparql "Q1: Full Traversal from intent1 (1-5 hops)" @'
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

# Q2
Invoke-Sparql "Q2: Capabilities with Decision AND Constraint (Intersection)" @'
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

# Q3
Invoke-Sparql "Q3: Artifact Lineage - what shaped art1?" @'
PREFIX ex: <http://example.com/>
SELECT ?relationship ?source_id ?source_name WHERE {
  ex:art1 ?rel ?source .
  FILTER(?rel IN (ex:derivedFrom, ex:influencedBy, ex:formattedBy))
  ?source ex:id ?source_id .
  OPTIONAL { ?source ex:name ?source_name }
  BIND(STRAFTER(STR(?rel), "http://example.com/") AS ?relationship)
}
ORDER BY ?relationship
'@

# Q4
Invoke-Sparql "Q4: Depth-Limited Traversal (max 3 hops)" @'
PREFIX ex: <http://example.com/>
SELECT DISTINCT ?node1_id ?node2_id WHERE {
  ex:intent1 ?p1 ?node1 .
  ?node1 ex:id ?node1_id .
  OPTIONAL {
    ?node1 ?p2 ?node2 .
    FILTER(isIRI(?node2))
    ?node2 ex:id ?node2_id .
  }
}
ORDER BY ?node1_id ?node2_id
'@

# Q5
Invoke-Sparql "Q5: All Constraints per Capability (Risk View)" @'
PREFIX ex: <http://example.com/>
SELECT ?cap_name ?constraint_type ?constraint_detail WHERE {
  ?constraint ex:constrains ?cap .
  ?cap ex:name ?cap_name .
  ?constraint ex:type ?constraint_type .
  ?constraint ex:constraint ?constraint_detail .
}
ORDER BY ?cap_name
'@

# Q6
Invoke-Sparql "Q6: Node Count by Type (Graph Verification)" @'
PREFIX ex: <http://example.com/>
SELECT ?type (COUNT(?s) AS ?count) WHERE {
  ?s a ?type .
}
GROUP BY ?type
ORDER BY DESC(?count)
'@

Write-Host "`n============================================" -ForegroundColor Green
Write-Host " All SPARQL queries complete." -ForegroundColor Green
Write-Host "============================================`n" -ForegroundColor Green
