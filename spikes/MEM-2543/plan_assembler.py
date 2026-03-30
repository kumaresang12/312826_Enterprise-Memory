"""Assemble pre-built journey plan JSONs in EXECUTION_PAYLOAD format."""

import json
import logging
from pathlib import Path

from method_parser import MethodContent
from sa_parser import StandardApproach

log = logging.getLogger(__name__)

# Max sentences for step descriptions
MAX_DESCRIPTION_SENTENCES = 2


def _truncate_to_sentences(text: str, n: int = MAX_DESCRIPTION_SENTENCES) -> str:
    """Keep the first n sentences of a text."""
    if not text:
        return ""
    # Split on sentence-ending punctuation followed by space
    parts = []
    current = ""
    for char in text:
        current += char
        if char in ".!?" and len(parts) < n:
            parts.append(current.strip())
            current = ""
    if current.strip() and len(parts) < n:
        parts.append(current.strip())
    return " ".join(parts)


def _build_fallback_description(method) -> str:
    """Build a description from deliverable summaries when method JSON is missing."""
    if not method.deliverables:
        return f"Execute the {method.title} method as part of the engagement plan."

    deliverable_names = [d.title for d in method.deliverables[:3] if d.title]
    if deliverable_names:
        listing = ", ".join(deliverable_names)
        return (
            f"Execute the {method.title} method to produce key deliverables. "
            f"Outputs include: {listing}."
        )
    return f"Execute the {method.title} method as part of the engagement plan."


def _build_assets_payload(method_content: MethodContent | None) -> dict | None:
    """Build the assets dict and summary for a step, or None if no assets."""
    if not method_content or not method_content.assets:
        return None

    assets: dict[str, list[dict]] = {}
    total = 0

    for pill_type, cards in method_content.assets.items():
        assets[pill_type] = [
            {
                "name": card.name,
                "description": card.description,
                "link": card.link,
            }
            for card in cards
        ]
        total += len(cards)

    return {
        "assets": assets,
        "asset_summary": {
            "total": total,
            "by_type": {pt: len(cards) for pt, cards in assets.items()},
        },
    }


def assemble_plan(
    sa: StandardApproach,
    method_content: dict[int, MethodContent],
) -> list[dict]:
    """Build an EXECUTION_PAYLOAD JSON array for a Standard Approach.

    Each method becomes one step, ordered sequentially within phases.
    Includes asset cards extracted from the method JSON.
    """
    steps = []
    step_num = 0
    missing_descriptions = 0

    for phase_idx, phase in enumerate(sa.phases, start=1):
        phase_label = f"Phase {phase_idx}: {phase.name}"

        for method in phase.methods:
            step_num += 1

            content = method_content.get(method.nid)

            # Get description: prefer method JSON, fall back to deliverable summaries
            raw_desc = content.what_is_it if content else None
            if raw_desc:
                description = _truncate_to_sentences(raw_desc)
            else:
                missing_descriptions += 1
                description = _build_fallback_description(method)

            step = {
                "phase": phase_label,
                "stepNumber": step_num,
                "stepName": method.title,
                "stepDescription": description,
            }

            asset_payload = _build_assets_payload(content)
            if asset_payload:
                step["assets"] = asset_payload["assets"]
                step["asset_summary"] = asset_payload["asset_summary"]

            steps.append(step)

    if missing_descriptions:
        log.info(
            "%s: %d/%d methods missing JSON descriptions (used fallback)",
            sa.title,
            missing_descriptions,
            step_num,
        )

    total_assets = sum(s.get("asset_summary", {}).get("total", 0) for s in steps)
    steps_with_assets = sum(1 for s in steps if "assets" in s)
    log.info(
        "%s: %d steps, %d with assets (%d total cards)",
        sa.title,
        len(steps),
        steps_with_assets,
        total_assets,
    )

    return steps


def assemble_all_plans(
    sas: list[StandardApproach],
    method_content: dict[int, MethodContent],
    output_dir: Path,
) -> dict[str, Path]:
    """Assemble and write journey plan JSONs for all SAs.

    Returns a mapping of sa_slug → output file path.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    plan_files: dict[str, Path] = {}

    for sa in sas:
        plan = assemble_plan(sa, method_content)
        out_path = output_dir / f"{sa.slug}.json"
        out_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        plan_files[sa.slug] = out_path
        log.info("Wrote plan for %s: %d steps → %s", sa.title, len(plan), out_path.name)

    return plan_files
