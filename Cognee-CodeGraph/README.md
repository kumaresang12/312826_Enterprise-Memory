# Cognee-CodeGraph

A POC sidecar that ingests a GitHub repository into a cognee
knowledge graph, then answers questions about the **impact** of code
changes by traversing that graph and emitting a fix plan with the
**traversed subgraph as visual evidence**.

Sister service to [`Cognee-Migration`](../Cognee-Migration/README.md).
Same architectural rule applies: this is one of the only modules in
the IH stack allowed to `import cognee`, because it builds the graph
in-process. The HTTP-only [`Cognee-Service`](../Cognee-Service/README.md)
proxy must NOT acquire SDK imports.

```mermaid
flowchart LR
    User[test-code.html] -->|"POST /ingest"| CG[Cognee-CodeGraph<br/>port 8093]
    User -->|"POST /impact, /fix-plan"| CG
    CG -->|"git clone"| GH[GitHub]
    CG -->|"tree-sitter parse"| TS[Language adapters<br/>py / js / ts / java]
    CG -->|"add_data_points + custom_edges"| CogneeSDK[cognee SDK in-process]
    CogneeSDK -->|"writes"| GraphDB[(Ladybug graph<br/>+ vector store)]
    CG -->|"visualize_graph()"| GraphDB
    User -.->|iframe| CG_Viz[/"GET /graph/html"/]
    User -.->|iframe| CG_Sub[/"GET /graph/subgraph"/]
```

## What it does

1. **Ingest** — clone a GitHub repo (or open a local checkout),
   parse each source file with the right tree-sitter grammar, and
   write the following nodes into cognee:
   - **Core structure**: `Repository`, `CodeFile`,
     `FunctionDefinition`, `ClassDefinition`, `ImportStatement`.
   - **Richer ontology**: `TestSymbol` (test functions / methods),
     `ApiRoute` (HTTP endpoints), `ConfigKey` (env / config knobs).
   - **Edges**: `defines`, `part_of`, `imports`, `calls`, `inherits`,
     plus `tests`, `serves`, `reads_config`.
   - **Optional semantic layer** (`run_cognify=true`): on top of
     the deterministic graph the pipeline runs `cognee.add` +
     `cognee.cognify` against the same dataset so the LLM-driven
     `Entity` / `EntityType` / `TextSummary` nodes are layered in.
2. **Impact analysis** — given a target (file + symbol, or free-text
   description), BFS over the **reverse** edges to find every symbol
   that depends on the target, then return that subgraph plus a flat
   list of impacted files. The traversal follows `calls`, `imports`,
   `inherits`, `tests`, `serves`, and `reads_config` edges so the
   blast radius covers production code, tests, exposed routes, and
   config consumers in one shot.
3. **PR impact analysis** — `POST /api/v1/code/pr-impact` accepts a
   unified diff (or a `base_ref`/`head_ref` pair, against a local
   checkout or a fresh clone), parses each hunk's line range, looks
   up the overlapping symbols in the dataset's graph, runs the same
   BFS, and returns a per-file changed-symbols breakdown plus the
   union impact subgraph. Useful for CI / webhooks.
4. **Fix plan with evidence** — feed the impacted-subgraph source
   snippets + the user's intent into the LLM via cognee's
   `LLMGateway` and ask for a structured `FixPlan`. Each step is
   stamped with the BFS chain of node IDs that justified it; the UI
   highlights that path inside the same subgraph view.

## Architecture alignment (architect view)

The senior architect's recommended split is preserved end-to-end:

| Concern                                  | Owner                              |
|------------------------------------------|------------------------------------|
| **Repo cloning** / file walk             | `repo_loader.py` (GitPython)       |
| **Deterministic syntax extraction**      | `language_adapters/*` (tree-sitter)|
| **Symbol resolution + custom edges**     | `symbol_table.py`                  |
| **Semantic enrichment (Entity / Type / TextSummary)** | `cognee.cognify` (opt-in flag) |
| **Memory + storage (graph + vectors)**   | cognee SDK (Ladybug + Lancedb)     |
| **Reverse traversal + impact scoring**   | `impact_analyzer.py`               |
| **Structured fix plan output**           | `fix_planner.py` (LLM-backed)      |
| **PR / diff -> seed mapping**            | `pr_impact.py`                     |

The deterministic detectors guarantee call/import/test/route edges
are never invented by an LLM. The semantic layer (`cognify`) is
strictly additive and opt-in — when enabled, both perspectives
coexist in the same dataset and the BFS traverses the union.

## Languages supported (POC)

| Extension              | Adapter                    | Grammar              |
|------------------------|----------------------------|----------------------|
| `.py`                  | `PythonAdapter`            | `python`             |
| `.js`, `.jsx`          | `JavaScriptAdapter`        | `javascript`         |
| `.ts`, `.tsx`          | `TypeScriptAdapter`        | `tsx` (or `typescript`) |
| `.java`                | `JavaAdapter`              | `java`               |

Adding a language is two files: drop a sibling adapter into
[`app/services/language_adapters/`](./app/services/language_adapters/)
and register its extensions in the package `__init__`.

## Running

Cognee-CodeGraph runs inside the **cognee venv** so it can `import
cognee` directly (same convention as Cognee-Migration).

```powershell
# 1. Activate the cognee venv.
C:\Projects\Reinv.AI\cognee\.venv\Scripts\Activate.ps1

# 2. Install the codegraph-specific extras (tree-sitter + GitPython).
#    cognee itself is already in this venv from your upstream install.
pip install -r C:\Projects\Reinv.AI\Branch\May22\IH\Cognee-CodeGraph\requirements.txt

# 3. Copy .env.example to .env and edit if you want.
copy C:\Projects\Reinv.AI\Branch\May22\IH\Cognee-CodeGraph\.env.example `
     C:\Projects\Reinv.AI\Branch\May22\IH\Cognee-CodeGraph\.env

# 4. Launch.
cd C:\Projects\Reinv.AI\Branch\May22\IH\Cognee-CodeGraph
python -m app.main
```

The service binds on **port 8093** by default, sitting next to:

| Port | Service              |
|------|----------------------|
| 8090 | Cognee-Service (HTTP proxy) |
| 8091 | Upstream `cognee --serve`   |
| 8092 | Cognee-Migration            |
| 8093 | **Cognee-CodeGraph**        |

Once running, browse to <http://localhost:8093/> — you'll be
redirected to the bundled `test-code.html` UI.

## Endpoints

| Method | Path                                                 | Purpose                                         |
|--------|------------------------------------------------------|-------------------------------------------------|
| GET    | `/health`                                            | Liveness probe                                  |
| POST   | `/api/v1/code/ingest`                                | Kick off a background ingest job (returns 202). Body field `run_cognify=true` opts into the semantic layer. |
| GET    | `/api/v1/code/jobs/{job_id}`                         | Poll job progress (includes test / route / config_key counts and cognify status) |
| GET    | `/api/v1/code/datasets/{name}/symbols`               | Autocomplete: list functions / classes          |
| POST   | `/api/v1/code/impact`                                | Impact analysis (returns seeds + subgraph + viz URL) |
| POST   | `/api/v1/code/pr-impact`                             | PR / diff impact (unified diff OR base/head refs) |
| POST   | `/api/v1/code/fix-plan`                              | Graph-evidenced fix plan                        |
| GET    | `/api/v1/code/graph/html?dataset_name=…`             | Cognee's native visualization (full dataset)    |
| GET    | `/api/v1/code/graph/subgraph?dataset_name=…&node_ids=…&highlight=…` | Focused vis-network subgraph |
| GET    | `/test-code.html`                                    | Bundled test UI                                 |

## API data flow (layman view)

What actually happens between the moment you click a button in
`test-code.html` and the JSON / visualisation that comes back.
Reading order matches the journey of a single repo through the
service.

### `GET /health`

- **What you ask**: "Is the service up?"
- **What it does**: returns a hard-coded `{"status":"ok"}`. No DB
  read, no SDK call, no upstream probe.
- **Use when**: confirming the process is bound to port 8093
  before debugging anything downstream.

### `POST /api/v1/code/ingest`

- **What you send**: dataset name + GitHub URL (or local path) +
  optional GitHub PAT + languages list + `run_cognify` flag.
- **What it does** (in a background `asyncio` task, behind
  `CODEGRAPH_LOCK` so two ingests never interleave SDK config):
  1. `repo_loader.clone_or_open` clones the repo into a per-job
     temp folder (`codegraph-<pid>-<uuid8>-<slug>`) using the
     supplied PAT, or just opens the local checkout. Per-call
     tokens beat env tokens.
  2. Walks every source file that matches the configured
     extensions and is under `CODEGRAPH_MAX_FILES`.
  3. Picks the right tree-sitter adapter per extension and parses
     each file **deterministically**. Output is a `ParsedFile`:
     symbols, imports, calls, test markers, route decorators,
     config reads.
  4. `symbol_table.build_graph` turns those records into cognee
     DataPoints: `Repository`, `CodeFile`, `FunctionDefinition`,
     `ClassDefinition`, `ImportStatement`, plus the
     architect-grade extras `TestSymbol`, `ApiRoute`,
     `ConfigKey`. Edges (`defines`, `part_of`, `imports`,
     `calls`, `inherits`, `tests`, `serves`, `reads_config`) are
     written as custom triples.
  5. Pushes everything through `cognee.add_data_points` +
     `cognee.add_custom_edges` so the nodes land in the Ladybug
     graph and the LanceDB vector store.
  6. If `run_cognify=true` — feeds the `CodeFile` / `CodePart`
     subset through `summarize_code` (other node types are filtered
     out because `CodeSummary.summarizes` is strictly typed
     `Union[CodeFile, CodePart]`) so the LLM layer
     (`Entity` / `EntityType` / `TextSummary`) lands on top of
     the deterministic graph. Opt-in because cognify costs
     embedding/LLM credits.
  7. Updates the in-memory `JOBS[job_id]` dict with progress
     counters (files, functions, classes, tests, routes, configs,
     per-edge totals, `cognify=skipped|success|failed`) and
     deletes the temp clone with a Windows-safe rmtree hook (the
     one that flips read-only git pack files writable before
     deleting them).
- **What you get back immediately**: `202 Accepted` + a `job_id`.
  The real work is async — poll `/jobs/{id}` below to follow it.

### `GET /api/v1/code/jobs/{job_id}`

- **What you ask**: "How far along is that ingest?"
- **What it does**: reads the `JOBS[job_id]` dict held in process
  memory and returns status + counts + final message.
- **Three states**:
  - `running` — still parsing or summarising. Counts update as
    work progresses, so this doubles as your live progress bar.
  - `success` — graph is queryable. Response carries the full
    per-edge breakdown so you can sanity-check the parser.
  - `failed` — error string + traceback hash. Use it to find the
    matching stack in the server log.
- **Note**: jobs live in memory only. Restarting the service
  erases the `JOBS` dict; the ingested graph itself survives in
  the Ladybug + LanceDB stores.

### `GET /api/v1/code/datasets/{name}/symbols`

- **What you ask**: "Which functions and classes does this graph
  know about?"
- **What it does**: queries the Ladybug graph for every node of
  type `FunctionDefinition` / `ClassDefinition` in the named
  dataset and returns a flat list of
  `{node_id, type, name, file_path, language}`.
- **Use when**: powering autocomplete in the Impact / Fix-plan
  tabs, or verifying that the parser actually saw the symbol you
  expected.

### `GET /api/v1/code/datasets/{name}/edges?type=…`

- **What you ask**: "Show me every edge of type `calls` (or
  `imports`, `inherits`, `tests`, `serves`, `reads_config`,
  `defines`, `part_of`)."
- **What it does**: scans the graph's edge collection for that
  type, looks up both endpoints, and returns
  `{source, target, properties}` triples — `node_id`, `type`,
  `name`, `file_path` on each end.
- **Use when**: debugging the parser ("did the detector even fire
  for this route?") or proving to yourself that a `calls` arrow
  exists between two functions before running impact.

### `POST /api/v1/code/impact`

- **What you send**: dataset name + a target. Two modes:
  - **Exact mode**: `file_path` + `symbol_name`. Use when you
    know precisely what you're changing.
  - **Description mode**: free-text `description` like "I'm about
    to change the `authenticate` function in
    `examples/auth/index.js`".
- **What it does**:
  1. Resolves seeds.
     - Exact mode: looks up the node whose file + name matches —
       usually exactly one node, sometimes 2-3 if names are
       ambiguous across files.
     - Description mode: runs vector search across the cognified
       graph. The query embedding is matched against every symbol
       + file embedding; the top-k closest become seeds. This is
       why a sentence mentioning `auth/index.js` can pull in 29
       seeds spanning several files — the embedding matches
       meaning, not exact tokens.
  2. `impact_analyzer.analyze_impact` runs a breadth-first search
     **backwards** over the reverse edges `calls`, `imports`,
     `inherits`, `tests`, `serves`, `reads_config`. Anything that
     can reach the seed through any reverse edge is "potentially
     impacted".
  3. Builds the impacted subgraph: the union of all visited nodes
     + the edges that connected them.
  4. Stamps a deterministic visualization URL pointing at
     `/api/v1/code/graph/subgraph?…` so the UI can embed it as
     an iframe.
- **What you get back**: `seeds`, flat `impacted_files`, the
  `subgraph` (nodes + edges), and the viz URL.
- **Layman take**: "Tell me everything that calls / imports /
  inherits / tests / exposes-as-a-route / reads-config-for the
  thing I'm about to change."

### `POST /api/v1/code/pr-impact`

- **What you send**: dataset name + one of three diff sources:
  1. `diff_text` — paste a unified diff directly.
  2. `Local checkout` — local repo path + `base_ref` + `head_ref`.
  3. `Clone GitHub` — GitHub URL + PAT + `base_ref` + `head_ref`.
- **What it does**:
  1. If clone mode: `_git_diff_clone` shells out via GitPython to
     `git clone` into a per-job temp folder (PAT-stamped URL,
     scrubbed from errors), then runs `git diff base...head`.
  2. Parses the unified diff hunk-by-hunk. Each hunk's new-side
     line range maps to a `(file, start_line, end_line)`
     coordinate.
  3. Looks up which `FunctionDefinition` / `ClassDefinition` in
     the dataset overlap those line ranges (within ±2 lines).
     Each overlap becomes a "changed symbol".
  4. Feeds the changed-symbol set as seeds into the same
     `impact_analyzer.analyze_impact` BFS used by `/impact`.
  5. Optionally asks the LLM via `LLMGateway` for a
     one-paragraph review summary when credits are available.
  6. Cleans up the temp clone with the same Windows-safe rmtree
     hook.
- **What you get back**: per-file breakdown
  (`{file, changed_lines, overlapping_symbols}`), the union
  impact subgraph, the viz URL, and the optional LLM summary.
- **Use when**: pre-merge CI / PR-bot review — the union subgraph
  is the "what this PR touches *beyond* the diff" answer.

### `POST /api/v1/code/fix-plan`

- **What you send**: dataset + target (same shape as `/impact`,
  exact or description) + free-text `intent` like "Add
  cancellation support to the authenticate flow."
- **What it does**:
  1. Calls `impact_analyzer.analyze_impact` exactly like
     `/impact` to compute seeds + the impacted subgraph.
  2. Pulls real source code for every node in the subgraph (from
     the graph's stored `source_code` properties) so the LLM
     sees actual signatures, not just names.
  3. Builds a prompt: system rules ("respect the subgraph, do
     not invent files outside it") + the user's intent + a
     structured dump of the subgraph + the source snippets.
  4. Calls `LLMGateway.acreate_structured_output` with the
     `FixPlan` Pydantic schema. Returns a strongly-typed plan: a
     list of `{file, summary, rationale, edits}` steps.
  5. `_stamp_edge_paths` walks each step: looks up the BFS chain
     from the affected file back to the seed in the subgraph and
     attaches that chain (list of node IDs) as the step's
     `evidence_path`. The UI's "Show evidence path" button
     re-renders `/graph/subgraph` with that chain highlighted.
- **What you get back**: structured `FixPlan` + the same subgraph
  + viz URL used by `/impact`.
- **Critical guarantee**: every plan step is bounded to files that
  already exist in the impacted subgraph. The LLM cannot invent
  files outside the BFS frontier — that's the entire reason for
  the graph-evidenced design.

### `GET /api/v1/code/graph/html?dataset_name=…`

- **What you ask**: "Show me the full graph for this dataset."
- **What it does**: calls cognee's native
  `cognee.api.v1.visualize.visualize_graph()` inside this same
  process (so it bypasses the cross-process file-lock issue
  documented in Cognee-Migration), gets back a self-contained
  HTML page (D3 force-directed), and returns it as `text/html`
  you can drop straight into an iframe.
- **Use when**: you want the architect-level overview of every
  node and every edge in the dataset.

### `GET /api/v1/code/graph/subgraph?dataset_name=…&node_ids=…&highlight=…`

- **What you ask**: "Show me just THIS slice of the graph" — pass
  the BFS-visited node set and optionally a `highlight` chain
  (the evidence path).
- **What it does**: builds a minimal `vis-network` HTML page (no
  Python rendering, no static assets — vis-network is pulled from
  CDN) with only those nodes + the edges that connect them, plus
  thicker borders / coloured edges on the highlight chain. Caps
  the render at ≤ 50 nodes so the page stays interactive.
- **Use when**: every `/impact`, `/pr-impact`, and `/fix-plan`
  response already carries a stamped URL pointing here; the UI's
  iframe just loads it.

## Demo path

1. Run `python -m app.main` and open <http://localhost:8093/>.
2. Fill in the **Ingest** form:
   - Dataset name: `codegraph-fastapi-utils`
   - GitHub URL: `https://github.com/dmontagu/fastapi-utils`
   - Languages: leave blank (uses default `py,js,jsx,ts,tsx,java`)
   - **Run cognee.cognify**: leave OFF for the first pass — toggle
     ON later to layer in semantic Entity / TextSummary nodes
     (costs LLM credits).
3. Click **Ingest**. The log polls every few seconds. On success
   you'll see counts of files / functions / classes / **tests** /
   **routes** / **config_keys** plus per-edge totals and a
   `cognify=skipped|success|failed` tag.
4. Switch to the **Impact** tab. File: `fastapi_utils/tasks.py`,
   symbol: `repeat_every`. Click **Run impact analysis**.
5. The right panel renders the BFS subgraph (≈ 10–20 nodes) with the
   seed as a star; left panel lists the impacted files. If the repo
   defines tests for `repeat_every` they show up as `TestSymbol`
   nodes in the subgraph; routes that serve a handler in this chain
   appear as `ApiRoute` nodes.
6. Switch to **PR impact**. Paste a unified diff (or pick
   `Local checkout` / `Clone GitHub` and supply `base_ref` /
   `head_ref`) and click **Analyze PR impact**. The left column
   lists each changed file with the overlapping symbols + which
   lines changed inside each one; the right column renders the
   union impact subgraph. The LLM also writes a one-paragraph
   review summary when available.
7. Switch to **Fix plan**. Same target + intent
   `"Add cancellation support."` and click **Generate fix plan**.
8. The plan renders on the left. Click *"Show evidence path"* under
   any step — the subgraph iframe re-renders with that BFS chain
   highlighted (thicker borders and edges).
9. Switch to **Full graph** to confirm the whole dataset's graph
   matches what cognee believes is stored.

## GitHub authentication (private repos)

Cloning a private repo (for `/ingest` or for the `Clone GitHub` mode
of `/pr-impact`) needs a Personal Access Token (PAT). Two ways to
supply it, in priority order:

1. **Per-call (recommended for shared deployments).** Paste the
   token into the **GitHub PAT** field in `test-code.html`, or send
   `github_token` as a string field on the JSON body. The model
   types it as a Pydantic `SecretStr`, so the value is never
   `repr()`-ed into a log line and never included in the job report
   or the response.
2. **Env fallback.** Set `COGNEE_CODEGRAPH_GITHUB_TOKEN` in `.env`
   for headless / single-tenant deployments. Used only when no
   per-call token is supplied.

In both cases the token is stamped into the clone URL using the
universal placeholder form
(`https://x-access-token:<token>@github.com/...`) for the duration
of one `git clone` invocation and scrubbed from any error message
that escapes the call. The placeholder username form is required
for fine-grained PATs and GitHub App tokens, and works for classic
PATs too — so callers don't have to know which PAT flavour they
hold. Scopes needed: classic `repo` for private repos, or
fine-grained PAT with `Contents: read` on the target repositories.

### Enterprise / SAML SSO orgs (Accenture, most large GitHub Enterprise installs)

If the repo lives in a SAML-SSO-enforced organisation, a perfectly
valid PAT is **still** rejected with
`Invalid username or token. Password authentication is not supported`
until the token has been **SSO-authorised** for that specific org:

1. Open <https://github.com/settings/tokens> (classic) or
   <https://github.com/settings/personal-access-tokens> (fine-grained).
2. Click the token you're using.
3. Look for the **Configure SSO** dropdown next to each org the
   token can reach.
4. Click **Authorize** for the target org (e.g. `Accenture-NEU`).
   You'll be redirected through the org's IdP (Azure AD /
   Ping / Okta) and back. The org name then shows as
   *Authorized* in the token's SSO list.

Until that authorisation step is done the symptom is identical to
"PAT is invalid" — same stderr, same error code — which is why
the inline hint mentions SSO first when this happens.

## Architecture details

- **`asyncio.Lock`** around every SDK section (`CODEGRAPH_LOCK` in
  [`app/dependencies.py`](./app/dependencies.py)). cognee's config
  singletons + ContextVars aren't safe to interleave; the lock
  serialises ingest / impact / fix-plan SDK calls.
- **Background ingest** — POST `/ingest` returns 202 immediately and
  starts an `asyncio.create_task`. The `JOBS` dict in
  [`app/dependencies.py`](./app/dependencies.py) tracks state; the
  UI polls `/jobs/{id}` for progress.
- **In-process visualization** — `GET /graph/html` calls
  `cognee.api.v1.visualize.visualize_graph()` directly in the same
  process that owns the Ladybug connection, sidestepping the
  cross-process file-lock problem Cognee-Migration documented.
- **Focused subgraph** — `GET /graph/subgraph` renders a small
  self-contained vis-network page (≤ 50 nodes), parameterised by
  `node_ids` + optional `highlight` chain. No build step, no
  static-files mount; the HTML pulls vis-network from a CDN.
- **LiteLLM patches** — [`app/_cognee_patches.py`](./app/_cognee_patches.py)
  reapplies the `dimensions` strip from `Cognee-Migration` AND clips
  every embedding input to `COGNEE_CODEGRAPH_EMBED_MAX_CHARS`
  (default 2000) so Bedrock-hosted Cohere models — which enforce a
  hard 2048-char wall per text and refuse to auto-truncate — don't
  413/422 on long function bodies or TextSummary nodes. When the
  patch fires you'll see `[PATCH/LITELLM] truncated N embedding
  input(s) to <max> chars …` in the service log.
- **Chunked graph writes** — `_write_to_cognee` in
  [`app/services/ingest_pipeline.py`](./app/services/ingest_pipeline.py)
  never sends the full node + edge set to cognee's `add_data_points`
  in one call. Instead it runs in two ordered phases:
  1. **Phase 1**: write all nodes in batches of
     `COGNEE_CODEGRAPH_WRITE_BATCH_SIZE` (default 500), no edges.
  2. **Phase 2**: write all custom edges in batches of the same
     size, no new nodes. Phase 1 finishes first so every edge
     target is guaranteed to exist when the edge lands.
  This avoids the **transaction-size** flavour of the Ladybug
  (Kuzu-fork) `csr_node_group.cpp:UNREACHABLE_CODE` assertion,
  which fires once a single transaction asks Ladybug to rebuild
  a very large CSR adjacency list at once. Chunked writes also
  give the UI a real per-batch progress message instead of a
  multi-minute opaque "writing…" wait. `summarize_code`'s output
  is chunked the same way for the same reason.
- **Self-loop + duplicate-edge prune** — the **content** flavour
  of the same Ladybug assertion fires on edges where
  ``source == target`` (recursive functions, circular imports,
  classes that name-match their own base) and on duplicate
  ``(source, target, relationship)`` triples within one
  transaction. `symbol_table.build_graph` runs a single defensive
  prune pass at the end that drops both classes of edge and logs
  the count
  (`[SYMBOLS] Pruned N self-loop + M duplicate edge(s)`). The
  per-call-site emitters above the prune deliberately stay
  permissive — having one chokepoint enforce the invariant is
  more auditable than scattering the check across nine append
  sites. Self-loops are also useless for impact-BFS, since the
  traversal would just revisit the same node.
- **Per-batch edge sample on failure** — Phase 2 wraps each batch
  in a try/except that logs `[INGEST/EDGE-DUMP] batch X/Y …
  sample: …` with the first/last edge triples of the failing
  batch before re-raising. If a future Ladybug build introduces
  a *new* content trigger, this trail lets you grep the offending
  edge type out of one log line instead of bisecting the dataset
  by hand.

## Known limitations

1. **Call resolution is name-based, not type-resolved.** Methods on
   different classes with the same name produce ambiguous `calls`
   edges. The resolver flags them with `ambiguous=true` so the UI
   can dim them later if needed.
2. **Cross-language boundaries aren't linked.** A Python backend
   called by a JS frontend via HTTP shows up as two disconnected
   components in v1.
3. **Repo size capped.** Default `CODEGRAPH_MAX_FILES=5000` and
   `CODEGRAPH_MAX_SYMBOLS=50000`. A monorepo will be rejected with
   a clear error; raise the caps via env if you need to demo on a
   large codebase, but be aware embedding cost scales linearly.
4. **Java imports use FQN-tail matching.** Same-package implicit
   imports work by name lookup; complex module path resolution
   (Maven `target/generated-sources`, etc.) is out of scope.
5. **JS/TS imports** only resolve relative paths (`./foo`,
   `../bar`). Bare specifiers (`react`, `@scope/pkg`) are treated as
   third-party and dropped.
6. **Test target resolution is name-based.** `test_validate_token`
   is matched to a production symbol named `validate_token`; tests
   with creative names (`test_handles_empty_input_gracefully`) land
   on the CodeFile of the test as the fallback target.
7. **API route detection covers the common stack only.** FastAPI /
   Flask / Express / Spring. NestJS-style `@Get('/path')` on a
   controller class, Django URLConf `path("...", view)`, Hapi
   `server.route({})` config blocks are NOT picked up in v1.
8. **Config key detection is read-only.** We detect *reads* of
   `os.environ` / `process.env` / `@Value("${X}")` /
   `System.getenv`. Writes / mutations / framework config-loader
   patterns (Pydantic `BaseSettings`, Spring `application.yml`)
   are out of scope.
9. **PR diff parser uses the new-side line range only.** Pure
   deletions are anchored on the line where they would have been;
   the analyzer falls back to the file-level seed set when no
   precise overlap is found.
10. **Output is a plan, not patches.** The fix planner emits a
    structured `FixPlan` (file + edit description + rationale +
    evidence path). Generating actual diffs is a Phase 2 add-on.

## Troubleshooting

| Symptom                                                                | Cause / fix                                                                                              |
|------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------|
| `ModuleNotFoundError: No module named 'cognee'` at startup             | Wrong venv. Activate `C:\Projects\Reinv.AI\cognee\.venv` and rerun `python -m app.main`.                 |
| `tree-sitter` adapter logs `could not load grammar`                    | `pip install tree-sitter-language-pack` inside the cognee venv. Restart the service.                     |
| `git clone failed: Authentication failed`                              | Private repo. Paste a GitHub PAT into the **GitHub PAT** field in the Ingest (or PR-impact / Clone GitHub) panel, OR set `COGNEE_CODEGRAPH_GITHUB_TOKEN=<pat>` in `.env` and restart. Per-call tokens override the env var. |
| `git clone failed: Authentication failed` even with a fresh PAT pasted in | Either (a) the PAT lacks scope (`repo` for classic / `Contents: read` for fine-grained on this repo), (b) the repo lives in a SAML-SSO org (Accenture-NEU, most enterprise GitHubs) and the PAT hasn't been SSO-authorised yet — go to <https://github.com/settings/tokens>, click the token, hit **Configure SSO -> Authorize** for that org, or (c) the service is running the old URL-injection logic — restart `python -m app.main`. The error message itself enumerates these three causes since the fix landed. |
| Job status stuck on `running` for > 10 min on a small repo             | Check the cognee logs — `summarize_code` will spam LiteLLM per node. The job log message tracks phases.   |
| `/graph/html` returns a 502 with `Subprocess init timed out`           | You're querying the URL on Cognee-Service (8090) instead of this service (8093). Use the CodeGraph URL.   |
| Fix plan renders but no evidence path on a step                        | The LLM chose a file outside the impacted subgraph. The plan still applies, just without graph evidence. |
| `BedrockException: Context Window Error - "expected maxLength: 2048"`  | Embedding text exceeded Cohere's per-input wall. The LiteLLM truncate patch clips inputs to `COGNEE_CODEGRAPH_EMBED_MAX_CHARS` (default 2000) — if you still see this, your running service was started before the patch was loaded; restart it. To accept fewer truncations, switch to an OpenAI `text-embedding-3-*` model and raise the env var to ~30000. |
| `RuntimeError: Assertion failed in file "...ladybug...csr_node_group.cpp" on line 416: UNREACHABLE_CODE` (during `Writing nodes + edges to cognee…`) | Two layered defences cover this: **(1)** chunked writes via `COGNEE_CODEGRAPH_WRITE_BATCH_SIZE` (default 500) keep each transaction below Ladybug's size threshold; **(2)** a defensive prune pass in `symbol_table.build_graph` drops self-loop edges (recursive functions, circular imports) and duplicate `(source, target, relationship)` triples — both classic CSR triggers. If the assertion still fires after these are in place, look for `[INGEST/EDGE-DUMP] batch X/Y …` in the service log: it prints the offending batch's edge sample so you can identify the trigger by type. As a last resort, drop the batch size to 200 and restart; if it persists at batch=200, the on-disk Kuzu data dir is likely corrupted by a prior crashed write — close the service, delete `<cognee venv>/cognee/.cognee_system/databases/`, restart. |
