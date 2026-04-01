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

headers = {
    "Authorization": f"Bearer {TOKEN}",
    "tenant-id": TENANT_ID,
    "classification-context": CONTEXT,
    "language": LANGUAGE,
}

ALREADY_SUBMITTED = {
    "application-managed-services",
    "application-migration-modernization-rehosting",
    "application-migration-modernization-replatforming",
    "art-reinvention",
    "continuous-threat-exposure-management-ctem",
    "cost-productivity-reinvention",
    "custom-software-development-agile",
    "custom-software-development",
    "data-platform-migration-rehosting",
    "data-platform-migration-replatforming",
    "data-platform-modernization",
    "dynamics-365-erp-implementation",
    "ecommerce-implementation",
    "generative-ai-agent-delivery",
    "identity-security",
}

plan_files = sorted(
    [f for f in os.listdir(PLANS_DIR) if f.endswith(".json")
     and f.replace(".json", "") not in ALREADY_SUBMITTED]
)

print(f"Ingesting {len(plan_files)} plan files...\n")

for fname in plan_files:
    slug = fname.replace(".json", "")
    source_id = f"{slug}-plan"
    path = os.path.join(PLANS_DIR, fname)

    with open(path) as f:
        steps = json.load(f)

    # Build readable text from structured JSON
    lines = [f"Method One Plan: {slug}\n"]
    for step in steps:
        lines.append(f"Phase: {step['phase']}")
        lines.append(f"Step {step['stepNumber']}: {step['stepName']}")
        lines.append(step["stepDescription"])
        lines.append("")
    text_content = "\n".join(lines)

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
