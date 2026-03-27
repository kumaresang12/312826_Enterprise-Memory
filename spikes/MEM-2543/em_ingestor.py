"""Ingest SA summary files into Enterprise Memory.

Usage as a standalone script:
    # Ingest baseline summaries (default directory)
    python em_ingestor.py --token <JWT>

    # Ingest discriminative summaries
    python em_ingestor.py --token <JWT> --dir output/summaries-discriminative

    # Ingest from any directory
    python em_ingestor.py --token <JWT> --dir /path/to/summaries
"""

import argparse
import logging
import time
from pathlib import Path

import requests

from config import (
    EM_ACCESS_TOKEN,
    EM_BASE_URL,
    EM_CLASSIFICATION_CONTEXT,
    EM_LANGUAGE,
    EM_TENANT_ID,
    SUMMARIES_DIR,
)

log = logging.getLogger(__name__)


def ingest_file(filepath: Path, source_id: str, token: str = "") -> dict:
    """Ingest a single file into EM via POST /v1/ingestions.

    Returns the ingestion response dict.
    """
    auth_token = token or EM_ACCESS_TOKEN
    if not auth_token:
        raise ValueError("EM access token is required. Set EM_ACCESS_TOKEN in .env or pass --token.")

    headers = {
        "Authorization": f"Bearer {auth_token}",
        "tenant-id": EM_TENANT_ID,
        "classification-context": EM_CLASSIFICATION_CONTEXT,
        "language": EM_LANGUAGE,
    }

    with open(filepath, "rb") as f:
        files = [("files", (filepath.name, f, "text/plain"))]
        params = {"source_id": source_id}

        response = requests.post(
            f"{EM_BASE_URL}/v1/ingestions",
            headers=headers,
            files=files,
            data=params,
            timeout=60,
        )

    response.raise_for_status()
    result = response.json()
    log.info(
        "Ingested %s → ingestion_id=%s, status=%s",
        filepath.name,
        result.get("ingestion_id"),
        result.get("ingestion_status"),
    )
    return result


def ingest_all(
    summary_files: dict[str, Path],
    token: str = "",
    delay_between: float = 1.0,
) -> list[dict]:
    """Ingest all SA summary files into EM.

    Args:
        summary_files: Mapping of sa_slug → text file path.
        token: EM access token (falls back to EM_ACCESS_TOKEN from config).
        delay_between: Seconds to wait between ingestions to avoid overwhelming EM.

    Returns:
        List of ingestion response dicts.
    """
    results = []
    total = len(summary_files)

    for i, (slug, filepath) in enumerate(summary_files.items(), start=1):
        log.info("Ingesting %d/%d: %s", i, total, slug)
        try:
            result = ingest_file(filepath, source_id=slug, token=token)
            results.append(result)
        except requests.RequestException as e:
            log.error("Failed to ingest %s: %s", slug, e)
            results.append({"source_id": slug, "error": str(e)})

        if i < total:
            time.sleep(delay_between)

    successful = sum(1 for r in results if "error" not in r)
    log.info("Ingestion complete: %d/%d successful", successful, total)
    return results


def ingest_directory(directory: Path, token: str = "") -> list[dict]:
    """Ingest all .txt files from a directory into EM.

    Uses the file stem (filename without extension) as the source_id.
    """
    txt_files = sorted(directory.glob("*.txt"))
    if not txt_files:
        log.error("No .txt files found in %s", directory)
        return []

    summary_files = {f.stem: f for f in txt_files}
    log.info("Ingesting %d summaries from %s", len(summary_files), directory)
    return ingest_all(summary_files, token=token)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Ingest SA summaries into Enterprise Memory")
    parser.add_argument("--token", help="EM access token (overrides .env)")
    parser.add_argument(
        "--dir",
        type=Path,
        default=SUMMARIES_DIR,
        help=f"Directory containing .txt summary files to ingest (default: {SUMMARIES_DIR})",
    )
    args = parser.parse_args()

    token = args.token or EM_ACCESS_TOKEN
    if not token:
        print("ERROR: No EM_ACCESS_TOKEN. Provide via .env or --token flag.")
        raise SystemExit(1)

    if not args.dir.exists():
        print(f"ERROR: Directory not found: {args.dir}")
        raise SystemExit(1)

    ingest_directory(args.dir, token=token)


if __name__ == "__main__":
    main()
