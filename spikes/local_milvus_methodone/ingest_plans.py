#!/usr/bin/env python3
"""Ingest all method_one_plans JSON files via POST /v1/ingestions."""
import json
import os
import sys
import tempfile
import time
import requests

BASE_URL = "http://localhost:8000"
TENANT_ID = "emtenant1"
CONTEXT = "method1"
LANGUAGE = "en"
PLANS_DIR = "src/reinvention_ai_enterprise_memory/data/method_one_plans"

token_file = ".token"
with open(token_file) as f:
    TOKEN = f.read().strip()
# .token already contains "Bearer <jwt>"; strip the prefix for the Authorization value
# if it starts with "Bearer " to avoid double-prefixing
if TOKEN.startswith("Bearer "):
    AUTH_HEADER = TOKEN
else:
    AUTH_HEADER = f"Bearer {TOKEN}"

headers = {
    "Authorization": AUTH_HEADER,
    "tenant-id": TENANT_ID,
    "classification-context": CONTEXT,
    "language": LANGUAGE,
}

plan_files = sorted(
    [f for f in os.listdir(PLANS_DIR) if f.endswith(".json")]
)

print(f"Ingesting {len(plan_files)} plan files...\n")

for fname in plan_files:
    slug = fname.replace(".json", "")
    source_id = f"{slug}-plan"
    path = os.path.join(PLANS_DIR, fname)

    with open(path) as f:
        steps = json.load(f)

    # Build readable text from structured JSON.
    # Each step is its own double-newline-separated paragraph so the
    # paragraph_chunker treats every step as one complete, self-contained chunk.
    paragraphs = [f"Method One Plan: {slug}"]
    for step in steps:
        para = (
            f"Phase: {step['phase']}\n"
            f"Step {step['stepNumber']}: {step['stepName']}\n"
            f"{step['stepDescription']}"
        )
        paragraphs.append(para)
    text_content = "\n\n".join(paragraphs) + "\n"

    # Write to temp file with .txt extension so EM accepts it
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", prefix=f"plan_{slug}_", delete=False
    ) as tmp:
        tmp.write(text_content)
        tmp_path = tmp.name

    try:
        with open(tmp_path, "rb") as fh:
            resp = requests.post(
                f"{BASE_URL}/v1/ingestions",
                headers=headers,
                files={"files": (f"{source_id}.txt", fh, "text/plain")},
                data={"source_id": source_id},
                timeout=30,
            )
        result = resp.json()
        st = result.get("ingestion_status") or result.get("detail", "ERR")
        chunks_info = f" ({result.get('total_documents', '?')} doc)" if st == "PENDING" else ""
        print(f"  {source_id} → {st}{chunks_info}")
    except Exception as e:
        print(f"  {source_id} → EXCEPTION: {e}")
    finally:
        os.unlink(tmp_path)

    time.sleep(0.3)

print("\nDone. All plans submitted.")
