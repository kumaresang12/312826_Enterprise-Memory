"""Generate document .txt files for ingestion into Enterprise Memory.

Generates:
- Per-solution documents (~10 types per solution)
- Per-asset documents (deduplicated, one per unique asset)
"""

import logging
from pathlib import Path

from config import (
    ASSET_DOCS_DIR,
    CONSOLE_BASE_URL,
    EVIDENCE_CONDENSATION_ENABLED,
    EVIDENCE_TARGET_CHARS,
    MAX_ASSETS_SECTION_CHARS,
    MAX_COMPONENTS_CHARS,
    MAX_DISCOVERY_CHARS,
    MAX_ECOSYSTEM_CHARS,
    MAX_SECTION_CHARS,
    MAX_SUSTAINABILITY_CHARS,
    SOLUTION_DOCS_DIR,
)
from html_utils import extract_kx_links, fix_mojibake, strip_html, truncate_text
from llm_client import call_llm
from slugify import slugify

log = logging.getLogger(__name__)


def _clean_satellite(row: dict | None, max_chars: int) -> str:
    """Extract and clean Description + Content from a satellite row."""
    if not row:
        return ""
    desc = strip_html(row.get("Description"))
    content = strip_html(row.get("Content"))
    combined = f"{desc}\n{content}" if desc and content else (desc or content)
    return truncate_text(combined, max_chars)


def _build_discovery(slug: str, name: str, data: dict, uid: str) -> str:
    """Build the discovery summary document."""
    sats = data["satellites"]
    sections = [f"Solution: {name}\n"]

    csuite_text = _clean_satellite(sats["csuite"].get(uid), MAX_SECTION_CHARS)
    if csuite_text:
        sections.append(f"BUSINESS CONTEXT & EXECUTIVE CHALLENGES:\n{csuite_text}\n")

    narrative_text = _clean_satellite(sats["narrative"].get(uid), MAX_SECTION_CHARS)
    if narrative_text:
        sections.append(f"SOLUTION OVERVIEW & BENEFITS:\n{narrative_text}\n")

    usp_text = _clean_satellite(sats["usp"].get(uid), MAX_SECTION_CHARS)
    if usp_text:
        sections.append(f"UNIQUE VALUE PROPOSITION:\n{usp_text}\n")

    components_text = _clean_satellite(sats["components"].get(uid), MAX_SECTION_CHARS)
    if components_text:
        sections.append(f"IMPLEMENTATION CAPABILITIES:\n{components_text}\n")

    # Add offerings
    offerings = data["offerings"].get(uid, [])
    unique_offerings = sorted({o["offering_name"] for o in offerings if o["offering_name"]})
    if unique_offerings:
        sections.append(f"OFFERINGS: {', '.join(unique_offerings)}\n")

    # Add key asset names (featured first)
    components = data["solution_components"].get(uid, [])
    featured = data["featured_assets"]
    featured_names = []
    other_names = []
    for asset in components:
        key = (uid, asset["asset_uid"])
        if key in featured:
            featured_names.append(asset["name"])
        else:
            other_names.append(asset["name"])

    asset_names = featured_names + other_names
    if asset_names:
        asset_text = "KEY ASSETS & TOOLS:\n"
        for aname in asset_names[:15]:  # Cap at 15 names for discovery
            asset_text += f"- {aname}\n"
        if len(asset_names) > 15:
            asset_text += f"- ... and {len(asset_names) - 15} more\n"
        sections.append(asset_text)

    full = "\n".join(sections)
    return truncate_text(full, MAX_DISCOVERY_CHARS)


def _build_satellite_doc(row: dict | None, max_chars: int) -> str | None:
    """Build a document from a single satellite row. Returns None if no content."""
    text = _clean_satellite(row, max_chars)
    return text if text.strip() else None


def _build_assets_in_context(uid: str, name: str, data: dict) -> str | None:
    """Build the solution-specific asset positioning document."""
    components = data["solution_components"].get(uid, [])
    if not components:
        return None

    details = data["asset_details"]
    featured = data["featured_assets"]
    offerings = data["offerings"].get(uid, [])

    # Build offering lookup: asset_uid -> [offering_names]
    offering_map: dict[str, list[str]] = {}
    for o in offerings:
        if o["offering_name"]:
            offering_map.setdefault(o["asset_uid"], []).append(o["offering_name"])

    sections = [f"Assets and Tools for {name}\n"]

    # Group by root category
    by_category: dict[str, list[dict]] = {}
    for asset in components:
        cat = asset["root_category"]
        by_category.setdefault(cat, []).append(asset)

    for category in ["Foundation Assets", "Enterprise Assets", "Solution Specific Assets", "Delivery Platforms"]:
        assets = by_category.get(category, [])
        if not assets:
            continue

        sections.append(f"\n{category}:")
        for asset in assets:
            key = (uid, asset["asset_uid"])
            detail = details.get(key, {})
            is_featured = key in featured
            asset_offerings = offering_map.get(asset["asset_uid"], [])

            parts = [f"\n{asset['name']}"]
            if is_featured:
                parts.append("This is a featured asset for this solution.")
            if asset["sub_category"]:
                parts.append(f"Category: {asset['sub_category']}.")
            if asset_offerings:
                parts.append(f"Mapped to offering(s): {', '.join(asset_offerings)}.")
            if detail.get("description"):
                parts.append(detail["description"])
            if detail.get("challenge"):
                parts.append(f"Challenge addressed: {detail['challenge']}")
            if detail.get("outcome"):
                parts.append(f"Expected outcomes: {detail['outcome']}")

            sections.append(" ".join(parts))

    full = "\n".join(sections)
    return full if len(full) > 100 else None


def _build_value_metrics(row: dict | None) -> str | None:
    """Build value metrics document from ST360 data as prose."""
    if not row:
        return None
    text = _clean_satellite(row, 10000)
    if not text.strip():
        return None
    return f"Value Metrics and Outcomes\n\n{text}"


EVIDENCE_SYSTEM_PROMPT = """You are extracting client stories from a large text block.
For each distinct client story or engagement reference you find, extract:
- Client name (or anonymized descriptor if no name given)
- Industry
- 2-3 sentence summary of the engagement and outcomes

Format each story as:
CLIENT: [name] | INDUSTRY: [industry]
[summary]

Separate stories with a blank line. Extract up to 20 stories. Focus on the most specific, outcome-oriented stories."""


def _condense_evidence(raw_stories: str, thought_leadership: str, slug: str) -> str:
    """Condense client stories via LLM summarization + append thought leadership."""
    parts = []

    if raw_stories and len(raw_stories) > EVIDENCE_TARGET_CHARS and EVIDENCE_CONDENSATION_ENABLED:
        try:
            # Truncate input to avoid exceeding LLM context
            input_text = raw_stories[:80000]
            summary = call_llm(
                EVIDENCE_SYSTEM_PROMPT,
                f"Extract client stories from the following text:\n\n{input_text}",
                temperature=0.0,
                max_tokens=4000,
            )
            parts.append(f"Client Stories and References\n\n{summary}")
            log.info("Condensed evidence for %s: %d -> %d chars", slug, len(raw_stories), len(summary))
        except Exception as e:
            log.warning("LLM condensation failed for %s: %s. Using truncated raw text.", slug, e)
            parts.append(f"Client Stories and References\n\n{truncate_text(raw_stories, EVIDENCE_TARGET_CHARS)}")
    elif raw_stories:
        parts.append(f"Client Stories and References\n\n{raw_stories}")

    if thought_leadership:
        parts.append(f"\nThought Leadership\n\n{thought_leadership}")

    return "\n".join(parts)


def generate_solution_documents(data: dict, output_dir: Path | None = None) -> dict[str, list[Path]]:
    """Generate all solution document files.

    Returns {slug: [list of generated file paths]}.
    """
    out = output_dir or SOLUTION_DOCS_DIR
    out.mkdir(parents=True, exist_ok=True)

    sats = data["satellites"]
    result: dict[str, list[Path]] = {}

    for sol in data["master_solutions"]:
        uid = sol["UId"]
        name = sol["EntityName"]
        slug = slugify(name)
        files: list[Path] = []

        # 1. Discovery
        discovery = _build_discovery(slug, name, data, uid)
        if discovery:
            p = out / f"{slug}--discovery.txt"
            p.write_text(discovery, encoding="utf-8")
            files.append(p)

        # 2-5. Core satellite documents
        doc_configs = [
            ("narrative", sats["narrative"].get(uid), MAX_SECTION_CHARS * 10),
            ("business-context", sats["csuite"].get(uid), MAX_SECTION_CHARS * 4),
            ("usp", sats["usp"].get(uid), MAX_SECTION_CHARS * 8),
            ("components", sats["components"].get(uid), MAX_COMPONENTS_CHARS),
        ]
        for suffix, row, max_c in doc_configs:
            text = _build_satellite_doc(row, max_c)
            if text:
                p = out / f"{slug}--{suffix}.txt"
                p.write_text(text, encoding="utf-8")
                files.append(p)

        # 6. Ecosystem
        text = _build_satellite_doc(sats["ecosystem"].get(uid), MAX_ECOSYSTEM_CHARS)
        if text:
            p = out / f"{slug}--ecosystem.txt"
            p.write_text(text, encoding="utf-8")
            files.append(p)

        # 7. Sustainability
        text = _build_satellite_doc(sats["sustainability"].get(uid), MAX_SUSTAINABILITY_CHARS)
        if text:
            p = out / f"{slug}--sustainability.txt"
            p.write_text(text, encoding="utf-8")
            files.append(p)

        # 8. Value metrics
        text = _build_value_metrics(sats["st360"].get(uid))
        if text:
            p = out / f"{slug}--value-metrics.txt"
            p.write_text(text, encoding="utf-8")
            files.append(p)

        # 9. Evidence (client stories + thought leadership)
        stories_text = _clean_satellite(sats["client_stories"].get(uid), 200000)
        tl_text = _clean_satellite(sats["thought_leadership"].get(uid), 5000)
        if stories_text or tl_text:
            evidence = _condense_evidence(stories_text, tl_text, slug)
            if evidence.strip():
                p = out / f"{slug}--evidence.txt"
                p.write_text(evidence, encoding="utf-8")
                files.append(p)

        # 10. Assets in context
        text = _build_assets_in_context(uid, name, data)
        if text:
            p = out / f"{slug}--assets-in-context.txt"
            p.write_text(text, encoding="utf-8")
            files.append(p)

        result[slug] = files

    log.info(
        "Generated solution documents: %d solutions, %d total files",
        len(result),
        sum(len(f) for f in result.values()),
    )
    return result


def _build_asset_prose(asset: dict) -> str:
    """Render a single asset's stable attributes as natural language prose."""
    parts = [asset["name"]]

    descriptors = []
    if asset.get("is_genai"):
        descriptors.append("GenAI-powered")
    if asset.get("asset_type"):
        descriptors.append(asset["asset_type"])
    if descriptors:
        parts[0] = f"{asset['name']} is a {' '.join(descriptors)} asset"

    if asset.get("platform") and asset["platform"] != "Other Assets":
        parts.append(f"on the {asset['platform']} platform")

    parts.append(".")

    if asset.get("onboarding_status"):
        parts.append(f"Onboarding status: {asset['onboarding_status']}.")

    if asset.get("industries"):
        industries = [i for i in asset["industries"] if i and i != "nan"]
        if industries:
            parts.append(f"Target industries: {', '.join(industries)}.")

    if asset.get("services"):
        services = [s for s in asset["services"] if s and s != "nan"]
        if services:
            parts.append(f"Services: {', '.join(services)}.")

    if asset.get("description"):
        desc = fix_mojibake(asset["description"]).replace("_x000D_", " ").strip()
        if desc:
            parts.append(f"\n{desc}")

    if asset.get("benefits"):
        benefit_lines = [f"- {fix_mojibake(b)}" for b in asset["benefits"][:10]]
        if benefit_lines:
            parts.append(f"\nBenefits:\n" + "\n".join(benefit_lines))

    if asset.get("use_case"):
        uc = strip_html(asset["use_case"]) if "<" in asset["use_case"] else fix_mojibake(asset["use_case"])
        uc = uc.replace("_x000D_", " ").strip()
        if uc:
            parts.append(f"\nUse cases: {uc}")

    return " ".join(parts[:3]) + " " + " ".join(parts[3:])


def generate_asset_documents(data: dict, output_dir: Path | None = None) -> dict[str, Path]:
    """Generate deduplicated asset document files.

    Returns {asset_slug: file_path}.
    """
    out = output_dir or ASSET_DOCS_DIR
    out.mkdir(parents=True, exist_ok=True)

    extract = data["asset_extract"]
    result: dict[str, Path] = {}

    for uid, asset in extract.items():
        asset_slug = slugify(asset["name"])
        prose = _build_asset_prose(asset)
        if len(prose) < 50:
            continue

        p = out / f"asset--{asset_slug}.txt"
        p.write_text(prose, encoding="utf-8")
        result[asset_slug] = p

    log.info("Generated %d asset documents", len(result))
    return result


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    from data_loader import load_all_data

    data = load_all_data()
    sol_docs = generate_solution_documents(data)
    asset_docs = generate_asset_documents(data)

    total_sol_files = sum(len(f) for f in sol_docs.values())
    print(f"\nGenerated {len(sol_docs)} solutions ({total_sol_files} files) in {SOLUTION_DOCS_DIR}")
    print(f"Generated {len(asset_docs)} asset documents in {ASSET_DOCS_DIR}")

    # Report sizes
    all_sol_sizes = [f.stat().st_size for files in sol_docs.values() for f in files]
    all_asset_sizes = [f.stat().st_size for f in asset_docs.values()]
    if all_sol_sizes:
        print(f"Solution doc sizes: {min(all_sol_sizes):,}-{max(all_sol_sizes):,} bytes, avg {sum(all_sol_sizes)//len(all_sol_sizes):,}")
    if all_asset_sizes:
        print(f"Asset doc sizes: {min(all_asset_sizes):,}-{max(all_asset_sizes):,} bytes, avg {sum(all_asset_sizes)//len(all_asset_sizes):,}")


if __name__ == "__main__":
    main()
