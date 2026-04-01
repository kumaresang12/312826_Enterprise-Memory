# Local MethodOne Milvus — Commands

---

## BEFORE ANYTHING — Start OrbStack and Milvus

### Step A — Open OrbStack app

Double-click OrbStack in your Applications folder, OR run:

```bash
open -a OrbStack
```

Wait for it to fully start (icon appears in menu bar).

### Step B — Start Milvus (run this ONCE, first time only)

```bash
curl -sfL https://raw.githubusercontent.com/milvus-io/milvus/master/scripts/standalone_embed.sh -o /tmp/standalone_embed.sh
bash /tmp/standalone_embed.sh start
```

This downloads and starts the Milvus Docker container. Takes ~60 seconds.

### Step C — Check Milvus is up

```bash
curl http://localhost:19530/healthz
```

Expected output: `OK`

If you see `Couldn't connect to server` — OrbStack is not open, go back to Step A.

---

## EVERY TIME after Milvus is up

### Step 1 — Navigate to spike directory

```bash
cd /Users/nitin.joseph/312826_Enterprise-Memory/spikes/local_milvus_methodone
```

### Step 2 — Check Ollama is running and model is available

```bash
ollama list
```

Expected: `mxbai-embed-large` in the list.

If not running:

```bash
brew services start ollama
```

### Step 3 — Import all 27 SA summaries into Milvus

```bash
../../.venv_local_milvus/bin/python3 import_method_one.py
```

Takes ~30 seconds. Only need to do this ONCE (or if you restart Milvus and lose data).

### Step 4 — Query — single query

```bash
../../.venv_local_milvus/bin/python3 query_method_one.py "We need to transform our SAP ERP system"
```

```bash
../../.venv_local_milvus/bin/python3 query_method_one.py "How do we build an ecommerce platform?"
```

```bash
../../.venv_local_milvus/bin/python3 query_method_one.py "How do we implement Agentic AI for a client?"
```

### Step 5 — Query — interactive mode (keep typing queries)

```bash
../../.venv_local_milvus/bin/python3 query_method_one.py
```

Type a query and press Enter. `Ctrl+C` to quit.

---

## Verify data in Milvus CLI (optional)

```bash
docker run -it --rm zilliz/milvus_cli:latest
```

Then inside the CLI prompt:

```
connect --uri http://host.docker.internal:19530
show collections
```

Expected: `_emmethodone_guidelines_en_embeddings` in the list.

---

## Notes

- OrbStack must be OPEN for docker/Milvus to work
- Ollama runs as a brew service on port `11434`
- Milvus runs via OrbStack on port `19530`
- Collection name matches production: `_emmethodone_guidelines_en_embeddings`
- Embeddings use `mxbai-embed-large` (1024-dim) — same dimension as production Cohere
