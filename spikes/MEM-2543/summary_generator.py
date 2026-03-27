"""Generate LLM discriminative summaries for each Standard Approach."""

import logging
from pathlib import Path

import requests

from llm_client import call_llm
from method_parser import MethodContent
from sa_parser import StandardApproach

log = logging.getLogger(__name__)

# SAs that are easily confused — the prompt explicitly asks the LLM to differentiate
SIMILAR_SA_GROUPS = [
    {"Application Managed Services", "Infrastructure Managed Services", "Operations Managed Services (Pre-Release)", "Unified Approach for Managed Services"},
    {"Application Migration & Modernization for Rehosting", "Application Migration & Modernization for Replatforming"},
    {"Data Platform Migration Rehosting", "Data Platform Migration Replatforming", "Data Platform Modernization"},
    {"Custom Software Development", "Custom Software Development Agile"},
    {"Continuous Threat Exposure Management (CTEM) (Pre-Release)", "Identity Security (Pre-Release)", "Infrastructure Vulnerability Management (Pre-Release)"},
]


def _find_similar_sas(sa_title: str) -> list[str]:
    """Find SAs in the same similarity group as this one."""
    for group in SIMILAR_SA_GROUPS:
        if sa_title in group:
            return sorted(group - {sa_title})
    return []


def _collect_method_entries(sa: StandardApproach, method_content: dict[int, MethodContent]) -> list[str]:
    """Collect rich method descriptions for the SA's most distinctive methods.

    Prioritises variant methods (SA-specific) and combines "What is it?"
    with "Why do you need it?" for richer context.
    """
    entries = []
    seen_titles = set()

    # First pass: variant methods (these are SA-specific and most differentiating)
    for phase in sa.phases:
        for m in phase.methods:
            if m.is_variant and m.nid in method_content and m.title not in seen_titles:
                mc = method_content[m.nid]
                parts = [f"- {m.title}:"]
                if mc.what_is_it:
                    parts.append(f"  What: {mc.what_is_it[:250]}")
                if mc.why_do_you_need_it:
                    parts.append(f"  Why: {mc.why_do_you_need_it[:250]}")
                entries.append("\n".join(parts))
                seen_titles.add(m.title)
            if len(entries) >= 8:
                break
        if len(entries) >= 8:
            break

    # Second pass: non-variant methods, up to 15 total
    for phase in sa.phases:
        for m in phase.methods:
            if m.title not in seen_titles and m.nid in method_content:
                mc = method_content[m.nid]
                parts = [f"- {m.title}:"]
                if mc.what_is_it:
                    parts.append(f"  What: {mc.what_is_it[:250]}")
                if mc.why_do_you_need_it:
                    parts.append(f"  Why: {mc.why_do_you_need_it[:250]}")
                entries.append("\n".join(parts))
                seen_titles.add(m.title)
            if len(entries) >= 15:
                break
        if len(entries) >= 15:
            break

    return entries


def _build_summary_prompt(
    sa: StandardApproach,
    all_sas: list[StandardApproach],
    method_content: dict[int, MethodContent],
) -> str:
    """Build the prompt for generating a discriminative summary."""
    similar_sa_titles = _find_similar_sas(sa.title)
    method_entries = _collect_method_entries(sa, method_content)

    # Build SA lookup for similar SA descriptions
    sa_by_title = {s.title: s for s in all_sas}

    other_sa_titles = [s.title for s in all_sas if s.title != sa.title]
    other_sas_list = "\n".join(f"- {t}" for t in other_sa_titles)

    # Build detailed contrast section with full descriptions of similar SAs
    contrast_section = ""
    if similar_sa_titles:
        similar_details = []
        for title in similar_sa_titles:
            sim_sa = sa_by_title.get(title)
            if sim_sa:
                sim_methods = _collect_method_entries(sim_sa, method_content)
                similar_details.append(
                    f'--- "{title}" ---\n'
                    f"What is it: {sim_sa.what_is_it}\n"
                    f"When to use it: {sim_sa.when_to_use_it}\n"
                    f"Key methods:\n{chr(10).join(sim_methods[:5])}"
                )

        contrast_section = f"""
CLOSELY SIMILAR STANDARD APPROACHES — read these carefully and differentiate from them:

{(chr(10) + chr(10)).join(similar_details)}

Your summary MUST make clear why a user would choose "{sa.title}" INSTEAD OF each similar SA above. Focus on the concrete differences — what specific scope, technology, or layer does this SA own that the others do not? Vague differentiation like "this is broader" or "consider X instead" is not enough."""

    return f"""Write a discriminative summary for the Standard Approach "{sa.title}" that will be stored as a document for semantic search retrieval.

A user will describe their engagement need in natural language (e.g., "We need to migrate our on-prem data warehouse to Azure" or "We're implementing Salesforce for our sales team"). This summary must contain the right terms and context so that vector search and BM25 keyword matching surface this SA for the right queries — and NOT for the wrong ones.

THIS SA's DESCRIPTION:
What is it: {sa.what_is_it}

Why do you need it: {sa.why_do_you_need_it}

When to use it: {sa.when_to_use_it}

KEY METHODS (with "What" and "Why" descriptions — these reveal what this SA actually does in practice and why each activity matters):
{chr(10).join(method_entries)}

ALL 27 STANDARD APPROACHES:
{other_sas_list}
{contrast_section}

OUTPUT FORMAT — you MUST use exactly this structure with these labelled sections:

Summary: <2-3 sentences. Lead with the single most distinguishing characteristic of this SA — the thing that separates it from all others. What specific layer, scope, or capability does it address?>

What this engagement involves: <3-5 sentences synthesised from the method descriptions above. Describe the concrete activities and work a team would perform during this engagement — not method names, but what actually happens in practice. Use language a client or delivery lead would recognise. This section should make clear what the SA's scope IS at a practical level, which is essential for matching against user prompts that describe what they need to do.>

Domain: <ONLY list industries or verticals that are specifically relevant to THIS SA. Do NOT list generic industries (finance, healthcare, retail) that apply equally to most SAs — that is wasted space that hurts retrieval. If this SA is industry-agnostic, say so and instead describe the specific business function or team it targets.>

Technology: <ONLY list technologies specific to this SA. Generic cloud platforms (Azure, AWS) should only appear if this SA specifically involves cloud migration or cloud-native work. Focus on the differentiating technologies, vendor products, and tools.>

Engagement type: <Be precise: greenfield implementation, lift-and-shift migration, replatforming, modernisation, ongoing managed services, strategic transformation, etc.>

Use when: <Describe the specific client situation in concrete terms. What has happened or what does the client need that makes THIS SA the right choice? Use language a client would actually say.>

Do not use when: <Be specific about what is out of scope. For each exclusion, name the exact alternative SA and explain the concrete difference — not just "consider X" but "X handles Y whereas this SA handles Z.">

RULES:
- Every section is mandatory — do not skip any
- CRITICAL: If a statement you're about to write would be equally true for 5+ other SAs, do not write it — it does not help retrieval
- Lead every section with the most differentiating information first
- In "Do not use when", explain the concrete boundary between this SA and each alternative
- Keep each section focused and concise (2-4 sentences max)
- Do not repeat the SA title in the Summary
- Do not use bold markdown formatting on the section labels"""


SUMMARY_SYSTEM_PROMPT = (
    "You are a technical writer producing summaries of enterprise methodology templates. "
    "These summaries will be embedded as vectors and indexed for BM25 keyword search. "
    "Your goal is to maximise retrieval precision: the right summary must surface for the right user query, "
    "and must NOT surface for queries that belong to a different Standard Approach."
)


def generate_summary(
    sa: StandardApproach,
    all_sas: list[StandardApproach],
    method_content: dict[int, MethodContent],
) -> str:
    """Generate a discriminative summary for a single SA."""
    prompt = _build_summary_prompt(sa, all_sas, method_content)
    summary = call_llm(SUMMARY_SYSTEM_PROMPT, prompt, temperature=0.3)
    log.info("Generated summary for %s (%d chars)", sa.title, len(summary))
    return summary


def generate_all_summaries(
    sas: list[StandardApproach],
    method_content: dict[int, MethodContent],
    output_dir: Path,
) -> dict[str, Path]:
    """Generate and write discriminative summaries for all SAs.

    Returns a mapping of sa_slug → output file path.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    summary_files: dict[str, Path] = {}

    for i, sa in enumerate(sas, start=1):
        log.info("Generating summary %d/%d: %s", i, len(sas), sa.title)
        try:
            summary = generate_summary(sa, sas, method_content)
        except requests.RequestException as e:
            log.error("LLM call failed for %s: %s", sa.title, e)
            summary = f"{sa.what_is_it} {sa.why_do_you_need_it} {sa.when_to_use_it}"
            log.warning("Using raw description fallback for %s", sa.title)

        content = f"Standard Approach: {sa.title}\n\n{summary}\n"

        out_path = output_dir / f"{sa.slug}.txt"
        out_path.write_text(content, encoding="utf-8")
        summary_files[sa.slug] = out_path

    log.info("Generated %d summaries", len(summary_files))
    return summary_files
