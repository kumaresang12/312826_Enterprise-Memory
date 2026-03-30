"""Parse method JSON files to build nid → content lookups."""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from html_utils import strip_html

log = logging.getLogger(__name__)


@dataclass
class AssetCard:
    name: str
    pill_type: str
    description: str
    link: str
    uuid: str


@dataclass
class MethodContent:
    what_is_it: str
    why_do_you_need_it: str
    is_variant: bool
    assets: dict[str, list[AssetCard]] = field(default_factory=dict)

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


def _extract_assets(sections: list[dict]) -> dict[str, list[AssetCard]]:
    """Walk all sections and extract asset cards, deduplicated by uuid.

    Returns assets grouped by pillType (e.g. "Asset", "Tool", "training").
    """
    seen_uuids: set[str] = set()
    by_type: dict[str, list[AssetCard]] = {}

    def walk(secs: list[dict]) -> None:
        for sec in secs:
            if sec is None:
                continue
            for comp in sec.get("components") or []:
                if comp is None:
                    continue
                pill = comp.get("pillType", "")
                for card in comp.get("cards") or []:
                    if card is None:
                        continue
                    node = card.get("node") or {}
                    bundle = node.get("bundle", "")
                    if bundle not in ("asset_tools_more", "training"):
                        continue
                    uuid = node.get("uuid", "")
                    if uuid in seen_uuids:
                        continue
                    if uuid:
                        seen_uuids.add(uuid)
                    link_obj = node.get("link") or {}
                    asset = AssetCard(
                        name=node.get("title", ""),
                        pill_type=pill,
                        description=node.get("description", "") or "",
                        link=link_obj.get("url", "") if isinstance(link_obj, dict) else "",
                        uuid=uuid,
                    )
                    by_type.setdefault(pill, []).append(asset)
            walk(sec.get("sections") or [])

    walk(sections)
    return by_type


def parse_method_content(method_dir: Path) -> dict[int, MethodContent]:
    """Read all method JSONs and return {nid: MethodContent}.

    Extracts "What is it?" and "Why do you need it?" sections (preferring
    variant-specific descriptions), plus asset cards grouped by pillType.
>>>>>>> Stashed changes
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
            assets = _extract_assets(sections)

            asset_count = sum(len(cards) for cards in assets.values())
            total_assets += asset_count

            if what_is_it or why_do_you_need_it or assets:
                methods[nid] = MethodContent(
                    what_is_it=what_is_it,
                    why_do_you_need_it=why_do_you_need_it,
                    is_variant=rd.get("isVariant", False),
                    assets=assets,
                )

        except (json.JSONDecodeError, KeyError) as e:
            log.warning("Failed to parse %s: %s", fp.name, e)

    methods_with_assets = sum(1 for m in methods.values() if m.assets)
    log.info(
        "Parsed %d methods (%d with descriptions, %d with assets, %d total asset cards)",
        len(methods),
        sum(1 for m in methods.values() if m.why_do_you_need_it),
        methods_with_assets,
        total_assets,
    )
    return methods
