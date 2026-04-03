"""Pre-build solution response JSON files for runtime lookup.

Each JSON contains assets (grouped by root category), KX documents, and
metadata for a single solution. At runtime, selecting a solution is just
a file read — analogous to how get_sa_plan() loads SA plan JSONs.

Usage:
    python solution_response_generator.py
"""

import csv
import html as html_mod
import json
import logging
import re
from collections import defaultdict
from pathlib import Path

from config import (
    ASSET_DESCRIPTION_CSV,
    ASSET_DETAILS_CSV,
    COMPONENTS_CSV,
    CONSOLE_BASE_URL,
    CSUITE_CSV,
    NARRATIVE_CSV,
    PROD_READY_CSV,
    SOLUTION_COMPONENT_CSV,
    SOLUTION_RESPONSES_DIR,
    USP_CSV,
)
from html_utils import extract_kx_links, fix_mojibake
from summary_generator import DEFAULT_MAX_SECTION_CHARS, _clean_section, load_csv_by_uid, slugify

log = logging.getLogger(__name__)

# Root category keys for the response JSON
_CATEGORY_KEYS = {
    "Foundation Assets": "foundation_assets",
    "Enterprise Assets": "enterprise_assets",
    "Solution Specific Assets": "solution_specific_assets",
    "Delivery Platforms": "delivery_platforms",
}


def _load_solution_components() -> dict[str, list[dict]]:
    """Load SolutionComponent.csv → {BriefcaseUId: [asset_info, ...]}."""
    data: dict[str, list[dict]] = defaultdict(list)
    with open(SOLUTION_COMPONENT_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            data[row["BriefcaseUId"]].append(
                {
                    "name": row["AssetName"],
                    "asset_uid": row["AssetUId"],
                    "root_category": row["AssetRootCategoryName"],
                    "sub_category": row["AssetSubCategoryName"] if row["AssetSubCategoryName"] not in ("", "NULL") else None,
                    "journey_title": row["JourneyTitle"],
                }
            )
    return dict(data)


def _load_asset_details() -> dict[str, dict[str, dict]]:
    """Load AssetDetails.csv → {BriefcaseUId: {AssetUId: detail_dict}}.

    Each detail_dict has: description, challenge, outcome, links.
    """
    by_solution: dict[str, dict[str, dict]] = defaultdict(dict)
    with open(ASSET_DETAILS_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            uid = row["BriefcaseUId"]
            asset_uid = row["AssetUId"]
            by_solution[uid][asset_uid] = {
                "description": fix_mojibake((row.get("AssetDescription") or "").strip()),
                "challenge": fix_mojibake((row.get("ChallengeDescription") or "").strip()),
                "outcome": fix_mojibake((row.get("OutcomeDescription") or "").strip()),
                "links": _parse_asset_links(row.get("Links") or ""),
                "is_genai": row.get("IsGenAI", "").strip().lower() == "true",
            }
    return dict(by_solution)


def _parse_asset_links(links_text: str) -> dict[str, str]:
    """Parse the Links field (e.g. 'Demo:https://...\\nURL:https://...') into a dict."""
    result: dict[str, str] = {}
    for line in links_text.split("\n"):
        line = line.strip()
        if not line:
            continue
        # Format: "Label:URL" or "Label Link:URL"
        match = re.match(r"^([^:]+?):\s*(https?://.+)$", line)
        if match:
            label = fix_mojibake(match.group(1).strip())
            url = match.group(2).strip()
            result[label] = url
    return result


def _load_solution_descriptions() -> dict[str, str]:
    """Load solution-level overview descriptions from the Asset Description CSV."""
    descriptions: dict[str, str] = {}
    with open(ASSET_DESCRIPTION_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["Type"] == "AssetsandPlatforms_Description":
                value = row.get("Value") or ""
                clean = fix_mojibake(re.sub(r"<[^>]+>", "", html_mod.unescape(value)).strip())
                if clean:
                    descriptions[row["SolutionTabletUId"]] = clean
    return descriptions


def _collect_kx_links(uid: str, satellite_data: dict[str, dict[str, dict]]) -> list[dict]:
    """Collect and deduplicate KX links across satellite CSVs for a solution."""
    all_links: list[dict] = []
    seen_urls: set[str] = set()

    source_names = {
        "narrative": "STSolutionNarrative",
        "csuite": "STCSuite",
        "usp": "STUSP",
        "components": "STSolutionComponents",
    }

    for key, source_name in source_names.items():
        row = satellite_data.get(key, {}).get(uid)
        if not row:
            continue
        for field in ("Description", "Content"):
            text = row.get(field, "")
            for link in extract_kx_links(text):
                url = link["url"]
                dedup_key = url if url else link["title"]
                if dedup_key not in seen_urls:
                    seen_urls.add(dedup_key)
                    all_links.append({**link, "source": source_name})

    return all_links


def generate_responses() -> dict[str, Path]:
    """Generate solution response JSON files.

    Returns mapping of slug → file path.
    """
    SOLUTION_RESPONSES_DIR.mkdir(parents=True, exist_ok=True)

    # Load master solutions
    master: list[dict] = []
    with open(PROD_READY_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            master.append(row)

    # Load asset data
    components = _load_solution_components()
    asset_details = _load_asset_details()
    sol_descriptions = _load_solution_descriptions()

    # Load satellite CSVs (used for both KX extraction and narrative sections)
    satellite_data = {
        "narrative": load_csv_by_uid(NARRATIVE_CSV),
        "csuite": load_csv_by_uid(CSUITE_CSV),
        "usp": load_csv_by_uid(USP_CSV),
        "components": load_csv_by_uid(COMPONENTS_CSV),
    }

    generated: dict[str, Path] = {}
    stats = {
        "with_assets": 0, "with_kx": 0, "total_assets": 0, "total_kx": 0,
        "assets_with_desc": 0,
    }

    for sol in master:
        uid = sol["UId"]
        name = sol["EntityName"]
        slug = slugify(name)

        # Build deep link
        deep_link_template = sol.get("DeepLink", "")
        deep_link = deep_link_template.replace("{0}", CONSOLE_BASE_URL) if deep_link_template else ""

        # Assets grouped by root category
        sol_assets = components.get(uid, [])
        sol_asset_details = asset_details.get(uid, {})
        assets_by_category: dict[str, list[dict]] = {key: [] for key in _CATEGORY_KEYS.values()}

        for asset in sol_assets:
            cat_key = _CATEGORY_KEYS.get(asset["root_category"])
            if cat_key is None:
                log.debug("Unknown root category %r for asset %r", asset["root_category"], asset["name"])
                cat_key = "solution_specific_assets"
            detail = sol_asset_details.get(asset["asset_uid"], {})

            if detail.get("description"):
                stats["assets_with_desc"] += 1

            assets_by_category[cat_key].append(
                {
                    "name": asset["name"],
                    "sub_category": asset["sub_category"],
                    "description": detail.get("description", ""),
                    "challenge": detail.get("challenge", ""),
                    "outcome": detail.get("outcome", ""),
                    "links": detail.get("links", {}),
                    "is_genai": detail.get("is_genai", False),
                }
            )

        # Journey title (take from first asset if available)
        journey_title = sol_assets[0]["journey_title"] if sol_assets else ""

        # Asset summary counts
        by_category_counts = {}
        for root_name, cat_key in _CATEGORY_KEYS.items():
            count = len(assets_by_category[cat_key])
            if count > 0:
                by_category_counts[root_name] = count

        # Narrative sections (same content as summary TXTs, for LLM synthesizer)
        narrative = {
            "business_context": _clean_section(
                satellite_data["csuite"].get(uid), DEFAULT_MAX_SECTION_CHARS
            ),
            "solution_overview": _clean_section(
                satellite_data["narrative"].get(uid), DEFAULT_MAX_SECTION_CHARS
            ),
            "unique_value_proposition": _clean_section(
                satellite_data["usp"].get(uid), DEFAULT_MAX_SECTION_CHARS
            ),
            "implementation_capabilities": _clean_section(
                satellite_data["components"].get(uid), DEFAULT_MAX_SECTION_CHARS
            ),
        }

        # KX documents
        kx_docs = _collect_kx_links(uid, satellite_data)

        response = {
            "slug": slug,
            "name": name,
            "uid": uid,
            "description": sol_descriptions.get(uid, ""),
            "narrative": narrative,
            "journey_title": journey_title,
            "deep_link": deep_link,
            "assets": assets_by_category,
            "asset_summary": {
                "total_assets": len(sol_assets),
                "by_category": by_category_counts,
            },
            "kx_documents": kx_docs,
        }

        filepath = SOLUTION_RESPONSES_DIR / f"{slug}.json"
        filepath.write_text(json.dumps(response, indent=2, ensure_ascii=False), encoding="utf-8")
        generated[slug] = filepath

        # Stats
        if sol_assets:
            stats["with_assets"] += 1
            stats["total_assets"] += len(sol_assets)
        if kx_docs:
            stats["with_kx"] += 1
            stats["total_kx"] += len(kx_docs)

    log.info(
        "Generated %d response JSONs: %d with assets (%d total, %d with descriptions), %d with KX docs (%d total)",
        len(generated),
        stats["with_assets"],
        stats["total_assets"],
        stats["assets_with_desc"],
        stats["with_kx"],
        stats["total_kx"],
    )
    return generated


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    generated = generate_responses()
    print(f"\nGenerated {len(generated)} solution response JSONs in {SOLUTION_RESPONSES_DIR}")


if __name__ == "__main__":
    main()
