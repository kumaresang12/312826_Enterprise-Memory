"""Parse method JSON files to build nid → content lookups."""

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from html_utils import strip_html

log = logging.getLogger(__name__)


@dataclass
class MethodContent:
    what_is_it: str
    why_do_you_need_it: str
    is_variant: bool


def _extract_section(subsections: list[dict], type_key: str) -> str:
    """Extract description text from a subsection by type, preferring variantDescription."""
    for sub in subsections:
        if sub.get("type") == type_key:
            # Prefer variantDescription if populated (domain-specific content)
            variant_desc = sub.get("variantDescription")
            if variant_desc and isinstance(variant_desc, str) and variant_desc.strip():
                return strip_html(variant_desc)
            return strip_html(sub.get("description", ""))
    return ""


def parse_method_content(method_dir: Path) -> dict[int, MethodContent]:
    """Read all method JSONs and return {nid: MethodContent}.

    Extracts both "What is it?" and "Why do you need it?" sections,
    preferring variant-specific descriptions when available.
    """
    methods: dict[int, MethodContent] = {}
    files = sorted(method_dir.glob("*.json"))
    log.info("Parsing %d method JSON files from %s", len(files), method_dir)

    for fp in files:
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            rd = data.get("responseData", {}).get("data", {})
            nid = rd.get("nid")
            if nid is None:
                continue

            sections = rd.get("sections", [])
            subsections = sections[0].get("sections", []) if sections else []

            what_is_it = _extract_section(subsections, "what_is_it")
            why_do_you_need_it = _extract_section(subsections, "why_do_you_need_it")

            if what_is_it or why_do_you_need_it:
                methods[nid] = MethodContent(
                    what_is_it=what_is_it,
                    why_do_you_need_it=why_do_you_need_it,
                    is_variant=rd.get("isVariant", False),
                )

        except (json.JSONDecodeError, KeyError) as e:
            log.warning("Failed to parse %s: %s", fp.name, e)

    log.info(
        "Parsed %d methods (%d with 'why do you need it' content)",
        len(methods),
        sum(1 for m in methods.values() if m.why_do_you_need_it),
    )
    return methods
