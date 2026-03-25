"""SA Ingestion Pipeline — main orchestrator.

Parses SA and method JSONs, generates summaries (baseline or discriminative),
pre-assembles journey plan JSONs, and optionally ingests into Enterprise Memory.

Usage:
    # Full pipeline: baseline summaries + plans + ingest
    python run_pipeline.py

    # Generate discriminative summaries instead of baseline
    python run_pipeline.py --discriminative

    # Skip LLM summary generation (use raw SA descriptions)
    python run_pipeline.py --skip-summaries

    # Skip EM ingestion (just parse, summarise, and assemble)
    python run_pipeline.py --skip-ingest

    # Skip both (just parse and assemble plans)
    python run_pipeline.py --skip-summaries --skip-ingest
"""

import argparse
import logging
import sys
from pathlib import Path

from config import (
    DISCRIMINATIVE_SUMMARIES_DIR,
    LLM_API_KEY,
    METHOD_JSON_DIR,
    PLANS_DIR,
    SA_JSON_DIR,
    SUMMARIES_DIR,
)
from em_ingestor import ingest_all
from method_parser import parse_method_content
from plan_assembler import assemble_all_plans
from sa_parser import parse_all_sas
from summary_generator import generate_all_summaries

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("pipeline")


def write_baseline_summaries(sas, output_dir: Path) -> dict[str, Path]:
    """Write summary files using raw SA descriptions (no LLM call)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    files = {}

    for sa in sas:
        phase_line = ", ".join(
            f"{p.name} ({len(p.methods)} methods)" for p in sa.phases
        )
        key_methods = []
        for phase in sa.phases:
            for m in phase.methods:
                if m.title not in key_methods:
                    key_methods.append(m.title)
                if len(key_methods) >= 20:
                    break
            if len(key_methods) >= 20:
                break

        content = (
            f"Standard Approach: {sa.title}\n\n"
            f"{sa.what_is_it}\n\n"
            f"{sa.why_do_you_need_it}\n\n"
            f"{sa.when_to_use_it}\n\n"
            f"Phases: {phase_line}\n\n"
            f"Key methods: {', '.join(key_methods)}\n"
        )

        out_path = output_dir / f"{sa.slug}.txt"
        out_path.write_text(content, encoding="utf-8")
        files[sa.slug] = out_path

    log.info("Wrote %d baseline summary files", len(files))
    return files


def main():
    parser = argparse.ArgumentParser(description="SA Ingestion Pipeline")
    parser.add_argument(
        "--discriminative",
        action="store_true",
        help="Generate discriminative summaries (LLM-generated, output to summaries-discriminative/)",
    )
    parser.add_argument(
        "--skip-summaries",
        action="store_true",
        help="Skip LLM summary generation; use raw SA descriptions",
    )
    parser.add_argument("--skip-ingest", action="store_true", help="Skip EM ingestion")
    args = parser.parse_args()

    if args.discriminative and args.skip_summaries:
        print("ERROR: --discriminative and --skip-summaries are mutually exclusive")
        raise SystemExit(1)

    summary_output_dir = DISCRIMINATIVE_SUMMARIES_DIR if args.discriminative else SUMMARIES_DIR

    if args.discriminative and not LLM_API_KEY:
        print("ERROR: LLM_API_KEY not set. Required for --discriminative.")
        raise SystemExit(1)

    # --- Step 1: Parse method JSONs ---
    log.info("=" * 60)
    log.info("STEP 1: Parsing method JSONs")
    log.info("=" * 60)
    method_content = parse_method_content(METHOD_JSON_DIR)
    method_descriptions = {nid: m.what_is_it for nid, m in method_content.items() if m.what_is_it}

    # --- Step 2: Parse SA JSONs ---
    log.info("=" * 60)
    log.info("STEP 2: Parsing SA JSONs")
    log.info("=" * 60)
    sas = parse_all_sas(SA_JSON_DIR)
    if not sas:
        log.error("No SAs parsed — aborting")
        sys.exit(1)

    # Report coverage
    all_method_nids = set()
    for sa in sas:
        all_method_nids.update(sa.unique_method_nids)
    covered = sum(1 for nid in all_method_nids if nid in method_content)
    log.info(
        "Method content coverage: %d/%d unique methods (%.1f%%)",
        covered,
        len(all_method_nids),
        100 * covered / len(all_method_nids) if all_method_nids else 0,
    )

    # --- Step 3: Generate summaries ---
    log.info("=" * 60)
    log.info("STEP 3: Generating summaries")
    log.info("=" * 60)
    if args.skip_summaries:
        log.info("Skipping LLM summaries — using raw descriptions")
        summary_files = write_baseline_summaries(sas, summary_output_dir)
    elif args.discriminative:
        log.info("Generating discriminative summaries → %s", summary_output_dir)
        summary_files = generate_all_summaries(sas, method_content, summary_output_dir)
    else:
        summary_files = write_baseline_summaries(sas, summary_output_dir)

    # --- Step 4: Assemble journey plan JSONs ---
    log.info("=" * 60)
    log.info("STEP 4: Assembling journey plans")
    log.info("=" * 60)
    plan_files = assemble_all_plans(sas, method_descriptions, PLANS_DIR)

    # --- Step 5: Ingest into EM ---
    if args.skip_ingest:
        log.info("Skipping EM ingestion (--skip-ingest)")
    else:
        log.info("=" * 60)
        log.info("STEP 5: Ingesting into Enterprise Memory")
        log.info("=" * 60)
        ingest_all(summary_files)

    # --- Summary ---
    log.info("=" * 60)
    log.info("PIPELINE COMPLETE")
    log.info("=" * 60)
    log.info("Standard Approaches parsed: %d", len(sas))
    log.info("Summary files written: %d → %s", len(summary_files), summary_output_dir)
    log.info("Plan files written: %d → %s", len(plan_files), PLANS_DIR)

    # Print a quick table
    print("\n" + "-" * 80)
    print(f"{'SA Title':<55} {'Methods':>7} {'Phases':>6}")
    print("-" * 80)
    for sa in sas:
        print(f"{sa.title:<55} {sa.method_count:>7} {len(sa.phases):>6}")
    print("-" * 80)
    print(f"{'TOTAL':<55} {sum(sa.method_count for sa in sas):>7}")


if __name__ == "__main__":
    main()
