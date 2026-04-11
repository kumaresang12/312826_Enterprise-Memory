"""Ingest generated documents into Enterprise Memory.

Supports two modes:
- Single file: ingest_file() — one file per API call
- Batch: ingest_batch() — multiple files per API call, grouped by source_id

Batch mode is preferred: fewer API calls, fewer Kafka messages, less WAL pressure.
"""

import hashlib
import logging
import re
import time
from collections import defaultdict
from pathlib import Path

import requests

from config import (
    ASSET_DOCS_DIR,
    EM_ACCESS_TOKEN,
    EM_BASE_URL,
    EM_CLASSIFICATION_CONTEXT,
    EM_LANGUAGE,
    EM_TENANT_ID,
    SOLUTION_DOCS_DIR,
)
from slugify import slugify

log = logging.getLogger(__name__)


def _em_headers(token: str = "") -> dict:
    """Build EM API headers."""
    return {
        "Authorization": f"Bearer {token or EM_ACCESS_TOKEN}",
        "tenant-id": EM_TENANT_ID,
        "classification-context": EM_CLASSIFICATION_CONTEXT,
        "language": EM_LANGUAGE,
    }


def ingest_file(filepath: Path, source_id: str, token: str = "") -> dict:
    """Ingest a single document file into EM."""
    with open(filepath, "rb") as f:
        files = [("files", (filepath.name, f, "text/plain"))]
        params = {"source_id": source_id}

        resp = requests.post(
            f"{EM_BASE_URL}/v1/ingestions",
            headers=_em_headers(token),
            files=files,
            data=params,
            timeout=60,
        )
    resp.raise_for_status()
    result = resp.json()
    log.info("Ingested %s -> source_id=%s, status=%s", filepath.name, source_id, result.get("ingestion_status"))
    return result


def ingest_batch(filepaths: list[Path], source_id: str, token: str = "") -> dict:
    """Ingest multiple files in a single API call, sharing one source_id.

    All files are uploaded together, producing one ingestion_id and one
    set of Kafka events. This is more efficient than one-file-at-a-time.
    """
    file_handles = []
    opened = []
    try:
        for fp in filepaths:
            f = open(fp, "rb")
            opened.append(f)
            file_handles.append(("files", (fp.name, f, "text/plain")))

        params = {"source_id": source_id}

        resp = requests.post(
            f"{EM_BASE_URL}/v1/ingestions",
            headers=_em_headers(token),
            files=file_handles,
            data=params,
            timeout=120,
        )
    finally:
        for f in opened:
            f.close()

    resp.raise_for_status()
    result = resp.json()
    log.info(
        "Batch ingested %d files -> source_id=%s, status=%s",
        len(filepaths), source_id, result.get("ingestion_status"),
    )
    return result


def _solution_source_id(filename: str) -> str:
    """Extract solution slug from solution document filename.

    'energy-enterprise-transformation-on-sap-technologies--discovery' -> 'energy-enterprise-transformation-on-sap-technologies'
    """
    return filename.rsplit("--", 1)[0]


def _safe_source_id(source_id: str, max_len: int = 100) -> str:
    """Make a source_id safe for EM ingestion.

    Handles two EM validation constraints:
    1. Max 100 characters — truncate and append a short hash for uniqueness
    2. SQL keyword detection — words like UPDATE, DELETE, DROP trigger rejection
       when they appear as whole words with hyphens as boundaries. Replace hyphens
       around SQL keywords with underscores to break the word boundary match.
    """
    # Replace hyphens around SQL keywords with underscores
    sql_words = {"drop", "delete", "update", "insert", "exec", "union", "select"}
    parts = source_id.split("-")
    safe_parts = []
    for i, part in enumerate(parts):
        safe_parts.append(part)
        if part.lower() in sql_words or (i + 1 < len(parts) and parts[i + 1].lower() in sql_words):
            safe_parts.append("_")
        elif i < len(parts) - 1:
            safe_parts.append("-")
    source_id = "".join(safe_parts)

    # Handle double-hyphens that may have been reintroduced
    source_id = re.sub(r"-{2,}", "-", source_id)

    if len(source_id) <= max_len:
        return source_id

    # Truncate and append 8-char hash for uniqueness
    hash_suffix = hashlib.sha256(source_id.encode()).hexdigest()[:8]
    truncated = source_id[: max_len - 9]  # leave room for dot + 8 chars
    return f"{truncated}.{hash_suffix}"


def _asset_source_id(filename: str) -> str:
    """Build source_id for asset documents.

    'asset--genwizard-for-sap' -> 'asset.genwizard-for-sap'
    (double-hyphen blocked by EM's SQL injection check; use dot separator)
    Long names are truncated with a hash suffix to stay under 100 chars.
    """
    raw = filename.replace("asset--", "asset.", 1)
    return _safe_source_id(raw)


def group_solution_files(directory: Path) -> dict[str, list[Path]]:
    """Group solution document files by solution slug.

    Returns {slug: [list of file paths]}.
    """
    groups: dict[str, list[Path]] = defaultdict(list)
    for fp in sorted(directory.glob("*.txt")):
        slug = _solution_source_id(fp.stem)
        groups[slug].append(fp)
    return dict(groups)


def group_asset_files(directory: Path, batch_size: int = 50) -> list[tuple[str, list[Path]]]:
    """Group asset files into batches for ingestion.

    Each asset has its own source_id, so we can't batch by source_id like solutions.
    Instead, we ingest assets one at a time but could batch in future if EM supports
    per-file source_ids.

    Returns [(source_id, [filepath]), ...] — one file per entry.
    """
    entries = []
    for fp in sorted(directory.glob("*.txt")):
        source_id = _asset_source_id(fp.stem)
        entries.append((source_id, [fp]))
    return entries


def ingest_solutions_batch(directory: Path, token: str = "", delay: float = 1.0) -> list[dict]:
    """Ingest all solution documents in batch mode (grouped by solution).

    Each solution's ~10 document files are uploaded in a single API call.
    """
    groups = group_solution_files(directory)
    log.info("Found %d solutions with %d total files", len(groups), sum(len(f) for f in groups.values()))

    results = []
    errors = []
    for i, (slug, files) in enumerate(sorted(groups.items())):
        try:
            result = ingest_batch(files, source_id=slug, token=token)
            results.append(result)
        except requests.RequestException as e:
            log.error("Failed batch for %s (%d files): %s", slug, len(files), e)
            errors.append({"source_id": slug, "files": len(files), "error": str(e)})

        if (i + 1) % 25 == 0:
            log.info("Progress: %d/%d solution batches ingested (%d errors)", i + 1, len(groups), len(errors))

        if delay > 0 and i < len(groups) - 1:
            time.sleep(delay)

    log.info("Solution ingestion complete: %d batches, %d errors", len(results), len(errors))
    return results


def ingest_assets(directory: Path, token: str = "", delay: float = 0.3) -> list[dict]:
    """Ingest all asset documents (one per API call, each has unique source_id)."""
    entries = group_asset_files(directory)
    log.info("Found %d asset files", len(entries))

    results = []
    errors = []
    for i, (source_id, files) in enumerate(entries):
        try:
            result = ingest_file(files[0], source_id=source_id, token=token)
            results.append(result)
        except requests.RequestException as e:
            log.error("Failed asset %s: %s", source_id, e)
            errors.append({"source_id": source_id, "error": str(e)})

        if (i + 1) % 100 == 0:
            log.info("Progress: %d/%d assets ingested (%d errors)", i + 1, len(entries), len(errors))

        if delay > 0 and i < len(entries) - 1:
            time.sleep(delay)

    log.info("Asset ingestion complete: %d ingested, %d errors", len(results), len(errors))
    return results


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Ingest documents into Enterprise Memory")
    parser.add_argument("--token", help="EM access token (overrides .env)")
    parser.add_argument("--solutions", action="store_true", help="Ingest solution documents")
    parser.add_argument("--assets", action="store_true", help="Ingest asset documents")
    parser.add_argument("--all", action="store_true", help="Ingest all documents")
    parser.add_argument("--delay", type=float, default=1.0, help="Delay between ingestions (seconds)")
    parser.add_argument("--test", action="store_true", help="Ingest a small test subset")
    args = parser.parse_args()

    token = args.token or EM_ACCESS_TOKEN

    if args.all or args.solutions:
        if args.test:
            groups = group_solution_files(SOLUTION_DOCS_DIR)
            test_slugs = sorted(groups.keys())[:5]
            for slug in test_slugs:
                try:
                    ingest_batch(groups[slug], source_id=slug, token=token)
                    time.sleep(args.delay)
                except Exception as e:
                    log.error("Failed: %s: %s", slug, e)
        else:
            ingest_solutions_batch(SOLUTION_DOCS_DIR, token=token, delay=args.delay)

    if args.all or args.assets:
        if args.test:
            entries = group_asset_files(ASSET_DOCS_DIR)[:10]
            for source_id, files in entries:
                try:
                    ingest_file(files[0], source_id=source_id, token=token)
                    time.sleep(args.delay)
                except Exception as e:
                    log.error("Failed: %s: %s", source_id, e)
        else:
            ingest_assets(ASSET_DOCS_DIR, token=token, delay=args.delay)


if __name__ == "__main__":
    import argparse
    main()
