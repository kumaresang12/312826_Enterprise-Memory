"""Quick script to ingest ARC solution summary files into Enterprise Memory.

Usage:
    # First, create the tenant if not already done:
    #   python dev_setup/create_tenant.py emtenant2 arc

    # Then ingest test ARC files:
    python dev_setup/ingest_arc_data.py

    # Or ingest ALL 147 solution files:
    python dev_setup/ingest_arc_data.py --all

    # Custom base URL:
    python dev_setup/ingest_arc_data.py --base-url http://localhost:8000

This ingests ARC solution summary .txt files via POST /v1/ingestions with source_id
set to the solution slug (e.g., 'art-of-reinvention'). The source_id is critical —
it's how the LLM selection maps retrieved chunks back to full summary text files
and solution response JSON files.
"""

import argparse
import logging
import os
import sys
import time

import requests
from dotenv import load_dotenv

# Add project root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

# A representative subset for quick testing
TEST_SLUGS = [
    "reimagine-banking-operations",
    "energy-enterprise-transformation-on-sap-technologies",
    "ai-led-insurance-transformation-for-underwriting",
]

SUMMARIES_DIR = os.path.join(
    os.path.dirname(__file__), "..", "src", "reinvention_ai_enterprise_memory",
    "data", "arc_summaries",
)

# Default config — adjust to match your local tenant
TENANT_ID = os.getenv("ARC_TENANT_ID", "emtenant2")
CLASSIFICATION_CONTEXT = os.getenv("ARC_CLASSIFICATION_CONTEXT", "arc")
LANGUAGE = os.getenv("ARC_LANGUAGE", "en")


def get_auth_token(base_url: str) -> str:
    """Get a token from Keycloak, or fall back to env var."""
    token = os.getenv("EM_ACCESS_TOKEN", "")
    if token:
        return token
    # If no token env var, try the dev master key approach
    token = os.getenv("LITELLM_API_KEY", "litellm-master-key-2026")
    return token


def ingest_file(base_url: str, filepath: str, slug: str, token: str) -> dict:
    """Ingest a single summary file with source_id = slug."""
    headers = {
        "Authorization": f"Bearer {token}",
        "tenant-id": TENANT_ID,
        "classification-context": CLASSIFICATION_CONTEXT,
        "language": LANGUAGE,
    }

    with open(filepath, "rb") as f:
        files = [("files", (os.path.basename(filepath), f, "text/plain"))]
        data = {"source_id": slug}

        resp = requests.post(
            f"{base_url}/v1/ingestions",
            headers=headers,
            files=files,
            data=data,
            timeout=60,
        )

    resp.raise_for_status()
    result = resp.json()
    log.info(
        "  ✓ %s → ingestion_id=%s, status=%s",
        slug,
        result.get("ingestion_id", "N/A"),
        result.get("ingestion_status", "N/A"),
    )
    return result


def main():
    parser = argparse.ArgumentParser(description="Ingest ARC solution summaries")
    parser.add_argument(
        "--base-url", default="http://localhost:8000",
        help="Enterprise Memory base URL (default: http://localhost:8000)",
    )
    parser.add_argument(
        "--all", action="store_true",
        help="Ingest all 147 solution files instead of the test subset",
    )
    parser.add_argument(
        "--token", default=None,
        help="Auth token (defaults to EM_ACCESS_TOKEN env var or LITELLM_API_KEY)",
    )
    args = parser.parse_args()

    token = args.token or get_auth_token(args.base_url)
    if not token:
        log.error("No auth token available. Set EM_ACCESS_TOKEN or pass --token.")
        sys.exit(1)

    # Determine which files to ingest
    if args.all:
        import glob
        txt_files = sorted(glob.glob(os.path.join(SUMMARIES_DIR, "*.txt")))
        slugs = [os.path.splitext(os.path.basename(f))[0] for f in txt_files]
    else:
        slugs = TEST_SLUGS
        txt_files = [os.path.join(SUMMARIES_DIR, f"{slug}.txt") for slug in slugs]

    # Verify files exist
    missing = [f for f in txt_files if not os.path.exists(f)]
    if missing:
        log.error("Missing summary files: %s", missing)
        sys.exit(1)

    log.info("Ingesting %d ARC solution summaries into %s (tenant=%s, context=%s, language=%s)",
             len(slugs), args.base_url, TENANT_ID, CLASSIFICATION_CONTEXT, LANGUAGE)
    log.info("Files: %s", ", ".join(slugs))

    results = []
    for slug, filepath in zip(slugs, txt_files):
        try:
            result = ingest_file(args.base_url, filepath, slug, token)
            results.append(result)
        except requests.RequestException as e:
            log.error("  ✗ Failed to ingest %s: %s", slug, e)
            results.append({"slug": slug, "error": str(e)})
        time.sleep(1)  # Give Kafka consumers time to process

    success = sum(1 for r in results if "error" not in r)
    log.info("\nDone: %d/%d ingested successfully", success, len(results))
    log.info("\nWait ~10-15 seconds for Kafka consumers to process, then test retrieval:")
    log.info(
        '  curl -X POST %s/v1/retrieval \\\n'
        '    -H "Content-Type: application/json" \\\n'
        '    -H "Authorization: Bearer %s" \\\n'
        '    -H "tenant-id: %s" \\\n'
        '    -H "classification-context: %s" \\\n'
        '    -H "language: %s" \\\n'
        '    -d \'{"search_query": "SAP intelligent enterprise transformation", "chunk_limit": 10, "arc_retrieval": true}\'',
        args.base_url, token[:20] + "...", TENANT_ID, CLASSIFICATION_CONTEXT, LANGUAGE,
    )


if __name__ == "__main__":
    main()
