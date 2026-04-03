"""Build solution summary TXT files for Enterprise Memory ingestion.

Combines content from 4 satellite CSVs (Narrative, CSuite, USP, Components)
into one rich summary per solution. KX links are stripped from the text
(they add noise to vector search) but extracted separately for the
response generator.

Usage:
    python summary_generator.py
    python summary_generator.py --max-section-chars 3000
"""

import argparse
import csv
import logging
import re
from collections import defaultdict
from pathlib import Path

from config import (
    ASSET_DETAILS_CSV,
    COMPONENTS_CSV,
    CSUITE_CSV,
    NARRATIVE_CSV,
    PROD_READY_CSV,
    SOLUTION_COMPONENT_CSV,
    SUMMARIES_DIR,
    USP_CSV,
)
from html_utils import fix_mojibake, strip_html, truncate_text

log = logging.getLogger(__name__)

# Default max characters per section (Description + Content combined, after HTML strip).
# 4 sections × 3000 chars + assets ≈ 13.5K chars ≈ ~3400 tokens — fits well for chunking.
DEFAULT_MAX_SECTION_CHARS = 3000

# Max characters for the KEY ASSETS & TOOLS section (shorter — asset lines are dense signal).
DEFAULT_MAX_ASSETS_CHARS = 1500


def slugify(name: str) -> str:
    """Convert a solution name to a URL-friendly slug."""
    slug = name.lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")
    return slug


def load_csv_by_uid(filepath: Path) -> dict[str, dict]:
    """Load a satellite CSV into a dict keyed by UId (first row per UId wins)."""
    data: dict[str, dict] = {}
    with open(filepath, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            uid = row["UId"]
            if uid not in data:
                data[uid] = row
    return data


def load_asset_summaries() -> dict[str, list[tuple[str, str]]]:
    """Load asset name + description pairs per solution for the KEY ASSETS section.

    Returns {BriefcaseUId: [(asset_name, description), ...]}.
    Descriptions come from AssetDetails.csv, joined by (BriefcaseUId, AssetUId).
    """
    # Load descriptions keyed by (BriefcaseUId, AssetUId)
    details: dict[str, dict[str, str]] = defaultdict(dict)
    with open(ASSET_DETAILS_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            desc = fix_mojibake((row.get("AssetDescription") or "").strip())
            if desc:
                details[row["BriefcaseUId"]][row["AssetUId"]] = desc

    # Load asset names from SolutionComponent, joining with descriptions
    result: dict[str, list[tuple[str, str]]] = defaultdict(list)
    with open(SOLUTION_COMPONENT_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            uid = row["BriefcaseUId"]
            asset_uid = row["AssetUId"]
            name = row["AssetName"]
            desc = details.get(uid, {}).get(asset_uid, "")
            result[uid].append((name, desc))

    return dict(result)


def _build_assets_section(
    assets: list[tuple[str, str]], max_chars: int
) -> str:
    """Build the KEY ASSETS & TOOLS section text from (name, description) pairs.

    Prioritises assets that have descriptions, sorted by description length
    (most informative first). Truncates the combined section to max_chars.
    """
    # Separate assets with and without descriptions
    with_desc = [(n, d) for n, d in assets if d]
    without_desc = [(n, d) for n, d in assets if not d]

    # Most informative descriptions first
    with_desc.sort(key=lambda x: len(x[1]), reverse=True)

    # Build lines: assets with descriptions first, then bare names
    lines: list[str] = []
    for name, desc in with_desc:
        # Trim individual descriptions to first sentence or 200 chars
        if len(desc) > 200:
            cut = desc[:200].rfind(". ")
            desc = desc[: cut + 1] if cut > 100 else desc[:200] + "..."
        lines.append(f"- {name}: {desc}")

    for name, _ in without_desc:
        lines.append(f"- {name}")

    combined = "\n".join(lines)
    return truncate_text(combined, max_chars)


def _clean_section(row: dict | None, max_chars: int) -> str:
    """Extract and clean Description + Content from a satellite row."""
    if not row:
        return ""
    desc = strip_html(row.get("Description"))
    content = strip_html(row.get("Content"))
    combined = f"{desc}\n{content}" if desc and content else (desc or content)
    return truncate_text(combined, max_chars)


def load_master_solutions() -> list[dict]:
    """Load the ProdReadyST master list."""
    solutions = []
    with open(PROD_READY_CSV, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            solutions.append(row)
    log.info("Loaded %d master solutions from ProdReadyST", len(solutions))
    return solutions


def generate_summaries(
    max_section_chars: int = DEFAULT_MAX_SECTION_CHARS,
    max_assets_chars: int = DEFAULT_MAX_ASSETS_CHARS,
) -> dict[str, Path]:
    """Generate summary TXT files for all solutions.

    Returns mapping of slug → file path.
    """
    SUMMARIES_DIR.mkdir(parents=True, exist_ok=True)

    master = load_master_solutions()
    narrative = load_csv_by_uid(NARRATIVE_CSV)
    csuite = load_csv_by_uid(CSUITE_CSV)
    usp = load_csv_by_uid(USP_CSV)
    components = load_csv_by_uid(COMPONENTS_CSV)
    asset_summaries = load_asset_summaries()

    log.info(
        "Satellite coverage: Narrative=%d, CSuite=%d, USP=%d, Components=%d",
        len(narrative),
        len(csuite),
        len(usp),
        len(components),
    )
    log.info("Asset summaries loaded for %d solutions", len(asset_summaries))

    generated: dict[str, Path] = {}
    assets_added = 0
    for sol in master:
        uid = sol["UId"]
        name = sol["EntityName"]
        slug = slugify(name)

        csuite_text = _clean_section(csuite.get(uid), max_section_chars)
        narrative_text = _clean_section(narrative.get(uid), max_section_chars)
        usp_text = _clean_section(usp.get(uid), max_section_chars)
        components_text = _clean_section(components.get(uid), max_section_chars)

        sections = [f"Solution: {name}"]

        if csuite_text:
            sections.append(f"\nBUSINESS CONTEXT & EXECUTIVE CHALLENGES:\n{csuite_text}")
        if narrative_text:
            sections.append(f"\nSOLUTION OVERVIEW & BENEFITS:\n{narrative_text}")
        if usp_text:
            sections.append(f"\nUNIQUE VALUE PROPOSITION:\n{usp_text}")
        if components_text:
            sections.append(f"\nIMPLEMENTATION CAPABILITIES:\n{components_text}")

        assets = asset_summaries.get(uid, [])
        if assets:
            assets_text = _build_assets_section(assets, max_assets_chars)
            if assets_text:
                sections.append(f"\nKEY ASSETS & TOOLS:\n{assets_text}")
                assets_added += 1

        summary = "\n".join(sections)
        filepath = SUMMARIES_DIR / f"{slug}.txt"
        filepath.write_text(summary, encoding="utf-8")
        generated[slug] = filepath

    log.info(
        "Generated %d solution summaries (%d with assets section) in %s",
        len(generated),
        assets_added,
        SUMMARIES_DIR,
    )
    return generated


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Generate solution summary TXT files")
    parser.add_argument(
        "--max-section-chars",
        type=int,
        default=DEFAULT_MAX_SECTION_CHARS,
        help=f"Max characters per section (default: {DEFAULT_MAX_SECTION_CHARS})",
    )
    args = parser.parse_args()

    generated = generate_summaries(max_section_chars=args.max_section_chars)
    print(f"\nGenerated {len(generated)} summaries in {SUMMARIES_DIR}")

    if generated:
        sizes = [p.stat().st_size for p in generated.values()]
        print(f"Size range: {min(sizes):,}–{max(sizes):,} bytes, avg {sum(sizes)//len(sizes):,}")


if __name__ == "__main__":
    main()
