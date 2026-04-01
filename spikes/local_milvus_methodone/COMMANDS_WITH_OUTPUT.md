# Local MethodOne — Commands and Real Outputs

---

## What is running locally and why

There are **two things** running on your Mac:

| What | Where | What it does |
|---|---|---|
| **Ollama** | `http://localhost:11434` | An AI model server. Converts text into 1024 numbers (a vector). Like a translator from words to maths. |
| **Milvus Lite** | `method_one_local.db` (a file on disk) | A mini vector database. Stores the 1024-number vectors so you can search them. No server, no Docker — just a file. |

**There are no curl requests against Milvus.** Everything goes through the Python scripts directly. The only thing on `localhost` is Ollama.

---

## The flow (what actually happens when you run the scripts)

```
import_method_one.py
        |
        |  reads each of the 27 .txt files (sap-core.txt, generative-ai-agent-delivery.txt, etc.)
        |
        v
   Ollama (localhost:11434)
        |
        |  converts text → [0.038, -0.015, 0.042, ... 1024 numbers]
        |
        v
   method_one_local.db  ← Milvus Lite stores the vector + text + slug in here


query_method_one.py "SAP ERP modernization"
        |
        |  sends query to Ollama → gets a vector for the query
        |
        v
   method_one_local.db  ← Milvus searches for closest stored vectors
        |
        v
   Returns top 5 matching SAs with similarity score
```

---

## Command 1 — Import all 27 SA summaries

```bash
cd /Users/nitin.joseph/312826_Enterprise-Memory/spikes/local_milvus_methodone
../../.venv_local_milvus/bin/python3 import_method_one.py
```

### Output

```
============================================================
MethodOne Local Milvus Import
Model  : mxbai-embed-large (1024-dim)
DB     : /Users/nitin.joseph/312826_Enterprise-Memory/spikes/local_milvus_methodone/method_one_local.db
Source : /Users/nitin.joseph/312826_Enterprise-Memory/src/reinvention_ai_enterprise_memory/data/method_one_summaries
============================================================

Ollama OK — embedding dim: 1024
Collection '_emmethodone_guidelines_en_embeddings' created.

Found 27 SA summaries. Starting import...

[01/27] application-managed-services
         Generating embedding... done.
[02/27] application-migration-modernization-rehosting
         Generating embedding... done.
[03/27] application-migration-modernization-replatforming
         Generating embedding... done.
[04/27] art-reinvention
         Generating embedding... done.
[05/27] continuous-threat-exposure-management-ctem
         Generating embedding... done.
[06/27] cost-productivity-reinvention
         Generating embedding... done.
[07/27] custom-software-development-agile
         Generating embedding... done.
[08/27] custom-software-development
         Generating embedding... done.
[09/27] data-platform-migration-rehosting
         Generating embedding... done.
[10/27] data-platform-migration-replatforming
         Generating embedding... done.
[11/27] data-platform-modernization
         Generating embedding... done.
[12/27] dynamics-365-erp-implementation
         Generating embedding... done.
[13/27] ecommerce-implementation
         Generating embedding... done.
[14/27] generative-ai-agent-delivery
         Generating embedding... done.
[15/27] identity-security
         Generating embedding... done.
[16/27] infrastructure-managed-services
         Generating embedding... done.
[17/27] infrastructure-vulnerability-management
         Generating embedding... done.
[18/27] journey-reinvented-operations
         Generating embedding... done.
[19/27] manufacturing-execution-systems
         Generating embedding... done.
[20/27] operations-managed-services
         Generating embedding... done.
[21/27] oracle-fusion-transformation
         Generating embedding... done.
[22/27] product-lifecycle-management-transformation
         Generating embedding... done.
[23/27] responsible-ai
         Generating embedding... done.
[24/27] salesforce-value-transformation-delivery
         Generating embedding... done.
[25/27] sap-core
         Generating embedding... done.
[26/27] transformation-strategy-integrated-roadmap
         Generating embedding... done.
[27/27] unified-approach-managed-services
         Generating embedding... done.

All 27 SA summaries imported into '_emmethodone_guidelines_en_embeddings'.
Database: /Users/nitin.joseph/312826_Enterprise-Memory/spikes/local_milvus_methodone/method_one_local.db
```

---

## Command 2 — Query: SAP ERP

```bash
../../.venv_local_milvus/bin/python3 query_method_one.py "We need to modernize our SAP ERP and move to S/4 HANA"
```

### Output

```
Query : "We need to modernize our SAP ERP and move to S/4 HANA"
======================================================================

#1  [0.6057]  application-migration-modernization-replatforming
     Standard Approach: Application Migration & Modernization for Replatforming

#2  [0.6044]  sap-core
     Standard Approach: SAP Core

#3  [0.5958]  dynamics-365-erp-implementation
     Standard Approach: Dynamics 365 ERP Implementation (Pre-Release)

#4  [0.5904]  application-migration-modernization-rehosting
     Standard Approach: Application Migration & Modernization for Rehosting

#5  [0.5800]  infrastructure-managed-services
     Standard Approach: Infrastructure Managed Services

======================================================================
```

---

## Command 3 — Query: Agentic AI

```bash
../../.venv_local_milvus/bin/python3 query_method_one.py "How do we implement Agentic AI for a client?"
```

### Output

```
Query : "How do we implement Agentic AI for a client?"
======================================================================

#1  [0.7440]  generative-ai-agent-delivery
     Standard Approach: Generative AI Agent Delivery

#2  [0.6339]  responsible-ai
     Standard Approach: Responsible AI (Pre-Release)

#3  [0.6084]  art-reinvention
     Standard Approach: Art of Reinvention (Continuously Evolving)

#4  [0.5104]  application-managed-services
     Standard Approach: Application Managed Services

#5  [0.5080]  ecommerce-implementation
     Standard Approach: eCommerce Implementation

======================================================================
```

---

## Command 4 — Query: eCommerce

```bash
../../.venv_local_milvus/bin/python3 query_method_one.py "Our client wants to build an ecommerce platform"
```

### Output

```
Query : "Our client wants to build an ecommerce platform"
======================================================================

#1  [0.6771]  ecommerce-implementation
     Standard Approach: eCommerce Implementation

#2  [0.6007]  salesforce-value-transformation-delivery
     Standard Approach: Salesforce Value Transformation Delivery

#3  [0.5955]  data-platform-modernization
     Standard Approach: Data Platform Modernization

#4  [0.5743]  custom-software-development
     Standard Approach: Custom Software Development

#5  [0.5712]  data-platform-migration-rehosting
     Standard Approach: Data Platform Migration Rehosting

======================================================================
```

---

## Command 5 — Query: Data migration

```bash
../../.venv_local_milvus/bin/python3 query_method_one.py "We need to migrate our data platform to the cloud"
```

### Output

```
Query : "We need to migrate our data platform to the cloud"
======================================================================

#1  [0.7166]  data-platform-migration-rehosting
     Standard Approach: Data Platform Migration Rehosting

#2  [0.7006]  data-platform-migration-replatforming
     Standard Approach: Data Platform Migration Replatforming

#3  [0.6534]  data-platform-modernization
     Standard Approach: Data Platform Modernization

#4  [0.6114]  infrastructure-managed-services
     Standard Approach: Infrastructure Managed Services

#5  [0.6074]  oracle-fusion-transformation
     Standard Approach: Oracle Fusion Transformation (Pre-Release)

======================================================================
```

---

## Command 6 — Query: Cybersecurity

```bash
../../.venv_local_milvus/bin/python3 query_method_one.py "Client needs help with cybersecurity and vulnerability management"
```

### Output

```
Query : "Client needs help with cybersecurity and vulnerability management"
======================================================================

#1  [0.6889]  infrastructure-vulnerability-management
     Standard Approach: Infrastructure Vulnerability Management (Pre-Release)

#2  [0.6503]  continuous-threat-exposure-management-ctem
     Standard Approach: Continuous Threat Exposure Management (CTEM) (Pre-Release)

#3  [0.6084]  identity-security
     Standard Approach: Identity Security (Pre-Release)

#4  [0.5334]  data-platform-modernization
     Standard Approach: Data Platform Modernization

#5  [0.5253]  infrastructure-managed-services
     Standard Approach: Infrastructure Managed Services

======================================================================
```

---

## How to read the results

```
#1  [0.6889]  infrastructure-vulnerability-management
     ^score        ^slug (filename = SA identifier)
```

- **Score** — similarity between query and SA summary (0 to 1, higher = more relevant)
- **Slug** — the SA identifier, matches the `.txt` filename and the `source_id` field in production Milvus
- **Top line** — first line of the summary text stored in the database

---

## Notes

- The database file is: `method_one_local.db` (in this folder)
- Source text files: `src/reinvention_ai_enterprise_memory/data/method_one_summaries/`
- Collection name (same as production): `_emmethodone_guidelines_en_embeddings`
- Ollama model: `mxbai-embed-large` — 1024 dimensions, same as production Cohere
