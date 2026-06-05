"""
Ingest ARC companion JSON files into Enterprise Memory for local ARC pipeline testing.

Each companion JSON (data/arc/companions/*.json) is converted to searchable text
using the same build_companion_summary() function used by the ARC retrieval pipeline
at query time, then posted to /v1/ingestions with source_id=<slug>.

This populates the Milvus collection (_em_arc_arc_en_embeddings) so that the
ARC pipeline's Step 2 vector search can match a user query to entity slugs.
The companion JSON files themselves (Step 5 data loading) are always read
directly from disk — no ingestion required for that layer.

Usage:
    # Create the em_arc tenant first (if not already done):
    #   python dev_setup/create_tenant.py --tenant-id em_arc --context arc \\
    #       --name "ARC Tenant" --model sonnet-4-5 --retrieval hybrid

    # Ingest a small test subset (5 companions):
    python dev_setup/ingest_arc_companions.py

    # Ingest all 147 companions:
    python dev_setup/ingest_arc_companions.py --all

    # Ingest only assets (1558 files — slow, optional):
    python dev_setup/ingest_arc_companions.py --assets

    # Custom base URL:
    python dev_setup/ingest_arc_companions.py --all --base-url http://localhost:8000
"""

import argparse
import io
import json
import logging
import os
import sys
import time

import requests
from dotenv import load_dotenv

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

# ARC tenant config
TENANT_ID = "em_arc"
CLASSIFICATION_CONTEXT = "arc"
LANGUAGE = "en"

DATA_DIR = os.path.join(
    os.path.dirname(__file__), "..", "src", "reinvention_ai_enterprise_memory", "data", "arc"
)
COMPANIONS_DIR = os.path.join(DATA_DIR, "companions")
ASSETS_DIR = os.path.join(DATA_DIR, "assets")

# Quick test subset — a representative variety of solution types
TEST_SLUGS = [
    "advanced-ai",
    "cost-productivity-reinvention",
    "responsible-ai",
    "enterprise-transformation-on-sap-technologies",
    "customer-service-reinvention",
]


def _build_solution_text(data: dict) -> str:
    """Convert a solution companion JSON to ingestion-ready plain text."""
    lines = []
    name = data.get("name", "Unknown Solution")
    slug = data.get("slug", "")
    deep_link = data.get("deep_link", "")

    lines.append(f"Solution: {name}")
    lines.append(f"Slug: {slug}")
    if deep_link:
        lines.append(f"Link: {deep_link}")

    journey = data.get("journey_title")
    if journey:
        lines.append(f"Journey: {journey}")

    industries = data.get("industries", [])
    if industries:
        lines.append(f"Industries: {', '.join(industries)}")

    services = data.get("services", [])
    if services:
        lines.append(f"Services: {', '.join(services)}")

    offerings = data.get("offerings", [])
    if offerings:
        lines.append(f"Offerings: {', '.join(offerings)}")

    kx_docs = data.get("kx_documents", [])
    if kx_docs:
        lines.append("\nKX Documents:")
        for doc in kx_docs[:10]:
            lines.append(f"  - {doc.get('title', 'Untitled')}")

    assets = data.get("assets", [])
    if assets:
        lines.append("\nKey Assets:")
        for asset in assets[:15]:
            asset_name = asset.get("name", "")
            category = asset.get("category", "")
            featured = " [FEATURED]" if asset.get("is_featured") else ""
            lines.append(f"  - {asset_name}{featured} ({category})" if category else f"  - {asset_name}{featured}")

    return "\n".join(lines)


def _build_asset_text(data: dict) -> str:
    """Convert an asset companion JSON to ingestion-ready plain text."""
    lines = []
    name = data.get("name", "Unknown Asset")
    slug = data.get("slug", data.get("em_slug", ""))

    lines.append(f"Asset: {name}")
    lines.append(f"Slug: {slug}")

    metadata = data.get("metadata", {})
    platform = metadata.get("platform")
    if platform:
        lines.append(f"Platform: {platform}")
    if metadata.get("is_genai"):
        lines.append("GenAI: Yes")

    desc = data.get("description", {})
    if isinstance(desc, dict):
        description_text = desc.get("description") or desc.get("short_description")
        if description_text:
            lines.append(f"\nDescription: {description_text}")

    benefits = data.get("benefits", [])
    if benefits:
        lines.append("\nBenefits:")
        for b in benefits[:5]:
            lines.append(f"  - {b}")

    solutions = data.get("solutions", [])
    if solutions:
        lines.append(f"\nSolutions: {', '.join(str(s) for s in solutions[:10])}")

    return "\n".join(lines)


def get_auth_token() -> str:
    token = os.getenv("EM_ACCESS_TOKEN", "")
    if token:
        return token
    return os.getenv("LITELLM_API_KEY", "")


def ingest_companion(base_url: str, slug: str, text: str, entity_type: str, token: str) -> dict:
    """Post companion text to /v1/ingestions with source_id=slug."""
    headers = {
        "Authorization": f"Bearer {token}",
        "tenant-id": TENANT_ID,
        "classification-context": CLASSIFICATION_CONTEXT,
        "language": LANGUAGE,
    }
    filename = f"{slug}.txt"
    file_bytes = text.encode("utf-8")

    resp = requests.post(
        f"{base_url}/v1/ingestions",
        headers=headers,
        files=[("files", (filename, io.BytesIO(file_bytes), "text/plain"))],
        data={"source_id": slug},
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()


def load_and_ingest(base_url: str, companion_dir: str, entity_type: str,
                    slugs: list[str] | None, token: str) -> tuple[int, int]:
    """Load JSON files and ingest them. Returns (success_count, fail_count)."""
    if slugs is not None:
        # Specific slugs requested
        files = [(s, os.path.join(companion_dir, f"{s}.json")) for s in slugs]
    else:
        # All files in directory
        files = []
        for fname in sorted(os.listdir(companion_dir)):
            if fname.endswith(".json"):
                slug = fname[:-5]
                files.append((slug, os.path.join(companion_dir, fname)))

    total = len(files)
    log.info("Ingesting %d %s(s) into %s ...", total, entity_type, base_url)

    success = 0
    fail = 0
    for i, (slug, filepath) in enumerate(files, 1):
        try:
            with open(filepath, encoding="utf-8") as f:
                data = json.load(f)

            text = _build_solution_text(data) if entity_type == "solution" else _build_asset_text(data)
            result = ingest_companion(base_url, slug, text, entity_type, token)
            ingestion_id = result.get("ingestion_id", "?")
            status = result.get("ingestion_status", "?")
            log.info("  [%d/%d] ✓ %s → %s [%s]", i, total, slug, ingestion_id, status)
            success += 1
        except Exception as e:
            log.error("  [%d/%d] ✗ %s → %s", i, total, slug, e)
            fail += 1

        # Brief pause to avoid overwhelming the API
        time.sleep(0.5)

    return success, fail


def main():
    parser = argparse.ArgumentParser(description="Ingest ARC companion data into Enterprise Memory")
    parser.add_argument("--base-url", default="http://localhost:8000",
                        help="Enterprise Memory base URL (default: http://localhost:8000)")
    parser.add_argument("--all", action="store_true",
                        help="Ingest all 147 companion (solution) files instead of test subset")
    parser.add_argument("--assets", action="store_true",
                        help="Also ingest asset files (1558 files — slow, optional)")
    parser.add_argument("--token", default=None,
                        help="Auth token (defaults to EM_ACCESS_TOKEN or LITELLM_API_KEY env var)")
    args = parser.parse_args()

    token = args.token or get_auth_token()
    if not token:
        log.error("No auth token. Set EM_ACCESS_TOKEN or LITELLM_API_KEY env var, or pass --token.")
        sys.exit(1)

    total_success = 0
    total_fail = 0

    # ── Companions (solutions) ──
    if args.all:
        slugs = None  # all files
        log.info("Mode: ALL companions")
    else:
        slugs = TEST_SLUGS
        log.info("Mode: TEST subset (%d companions). Use --all to ingest all 147.", len(slugs))

    s, f = load_and_ingest(args.base_url, COMPANIONS_DIR, "solution", slugs, token)
    total_success += s
    total_fail += f

    # ── Assets (optional) ──
    if args.assets:
        log.info("\nIngesting assets (this will take a while)...")
        s, f = load_and_ingest(args.base_url, ASSETS_DIR, "asset", None, token)
        total_success += s
        total_fail += f

    log.info("\n%s", "=" * 60)
    log.info("Done: %d succeeded, %d failed", total_success, total_fail)
    log.info(
        "\nWait ~30s for Kafka consumers to process, then test ARC retrieval:\n"
        "  curl -X POST %s/v1/retrieval \\\n"
        "    -H 'Content-Type: application/json' \\\n"
        "    -H 'Authorization: Bearer %s...' \\\n"
        "    -H 'tenant-id: em_arc' \\\n"
        "    -H 'classification-context: arc' \\\n"
        "    -H 'language: en' \\\n"
        "    -d '{\"search_query\": \"AI-led digital transformation\", "
        "\"chunk_limit\": 10, \"arc_retrieval\": true}'",
        args.base_url,
        token[:20],
    )


if __name__ == "__main__":
    main()
