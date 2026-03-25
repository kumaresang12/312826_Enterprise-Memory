"""Assemble pre-built journey plan JSONs in EXECUTION_PAYLOAD format."""

import json
import logging
from pathlib import Path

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


def assemble_plan(
    sa: StandardApproach,
    method_descriptions: dict[int, str],
) -> list[dict]:
    """Build an EXECUTION_PAYLOAD JSON array for a Standard Approach.

    Each method becomes one step, ordered sequentially within phases.
    """
    steps = []
    step_num = 0
    missing_descriptions = 0

    for phase_idx, phase in enumerate(sa.phases, start=1):
        phase_label = f"Phase {phase_idx}: {phase.name}"

        for method in phase.methods:
            step_num += 1

            # Get description: prefer method JSON, fall back to deliverable summaries
            raw_desc = method_descriptions.get(method.nid)
            if raw_desc:
                description = _truncate_to_sentences(raw_desc)
            else:
                missing_descriptions += 1
                description = _build_fallback_description(method)

            steps.append({
                "phase": phase_label,
                "stepNumber": step_num,
                "stepName": method.title,
                "stepDescription": description,
            })

    if missing_descriptions:
        log.info(
            "%s: %d/%d methods missing JSON descriptions (used fallback)",
            sa.title,
            missing_descriptions,
            step_num,
        )

    return steps


def assemble_all_plans(
    sas: list[StandardApproach],
    method_descriptions: dict[int, str],
    output_dir: Path,
) -> dict[str, Path]:
    """Assemble and write journey plan JSONs for all SAs.

    Returns a mapping of sa_slug → output file path.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    plan_files: dict[str, Path] = {}

    for sa in sas:
        plan = assemble_plan(sa, method_descriptions)
        out_path = output_dir / f"{sa.slug}.json"
        out_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        plan_files[sa.slug] = out_path
        log.info("Wrote plan for %s: %d steps → %s", sa.title, len(plan), out_path.name)

    return plan_files
