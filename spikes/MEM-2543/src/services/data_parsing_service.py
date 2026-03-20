"""Parse raw Method One JSON files, strip HTML, extract text chunks.

Chunking follows the natural semantic boundaries in the data:
- Each component (consideration, practice, risk, procedural step) = one chunk
- Description-level fields (what_is_it, why_do_you_need_it) = one chunk per entity
- No arbitrary character-count splitting
"""

import json
import logging
import re
from html.parser import HTMLParser
from pathlib import Path

from src.schema.models import PreparedChunk

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# HTML stripping
# ---------------------------------------------------------------------------

class _HTMLStripper(HTMLParser):
    """Strip HTML tags and decode entities."""

    def __init__(self):
        super().__init__()
        self.result = []
        self._in_li = False

    def handle_starttag(self, tag, attrs):
        if tag == "li":
            self._in_li = True
            self.result.append("\n- ")
        elif tag == "br":
            self.result.append("\n")
        elif tag == "p":
            self.result.append("\n")

    def handle_endtag(self, tag):
        if tag == "li":
            self._in_li = False
        elif tag in ("p", "ul", "ol"):
            self.result.append("\n")

    def handle_data(self, data):
        self.result.append(data)

    def handle_entityref(self, name):
        entities = {"nbsp": " ", "amp": "&", "lt": "<", "gt": ">", "quot": '"'}
        self.result.append(entities.get(name, f"&{name};"))

    def handle_charref(self, name):
        try:
            if name.startswith("x"):
                self.result.append(chr(int(name[1:], 16)))
            else:
                self.result.append(chr(int(name)))
        except (ValueError, OverflowError):
            self.result.append(f"&#{name};")


def strip_html(html_str: str | None) -> str:
    """Strip HTML tags, decode entities, collapse whitespace."""
    if not html_str:
        return ""
    stripper = _HTMLStripper()
    stripper.feed(html_str)
    text = "".join(stripper.result)
    # Collapse multiple whitespace while preserving intentional newlines
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ---------------------------------------------------------------------------
# JSON loading helpers
# ---------------------------------------------------------------------------

def load_method_json(filepath: Path) -> dict | None:
    """Load and unwrap responseData.data from a method JSON file."""
    try:
        with open(filepath) as f:
            raw = json.load(f)
        return raw["responseData"]["data"]
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        logger.warning("Could not load method %s: %s", filepath.name, e)
        return None


def load_deliverable_json(filepath: Path) -> dict | None:
    """Load and unwrap responseData.data from a deliverable JSON file."""
    try:
        with open(filepath) as f:
            raw = json.load(f)
        return raw["responseData"]["data"]
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        logger.warning("Could not load deliverable %s: %s", filepath.name, e)
        return None


# ---------------------------------------------------------------------------
# Section navigation helpers
# ---------------------------------------------------------------------------

def _safe_list(val) -> list:
    return val if isinstance(val, list) else []


def _find_subsections(sections: list, type_name: str) -> list[dict]:
    """Walk 2-level section nesting, return all subsections matching type."""
    results = []
    for top in _safe_list(sections):
        for sub in _safe_list(top.get("sections")):
            if sub.get("type") == type_name:
                results.append(sub)
    return results


def _find_subsection(sections: list, type_name: str) -> dict | None:
    hits = _find_subsections(sections, type_name)
    return hits[0] if hits else None


# ---------------------------------------------------------------------------
# Chunk builder
# ---------------------------------------------------------------------------

def _make_chunk(
    nid: int,
    section_type: str,
    idx: int,
    text: str,
    meta: dict,
) -> PreparedChunk | None:
    """Create a PreparedChunk if text is non-empty."""
    text = text.strip()
    if not text:
        return None
    return PreparedChunk(
        chunk_id=f"{nid}_{section_type}_{idx}",
        nid=nid,
        bundle=meta.get("bundle", ""),
        title=meta.get("title", ""),
        text=text,
        section_type=section_type,
        method_group=meta.get("method_group", ""),
        is_variant=meta.get("is_variant", False),
        parent_nid=meta.get("parent_nid", 0),
        standard_approaches=meta.get("standard_approaches", []),
        upstream_method_ids=meta.get("upstream_method_ids", []),
        downstream_method_ids=meta.get("downstream_method_ids", []),
        is_cross_cutting=meta.get("is_cross_cutting", False),
        placement_detail=meta.get("placement_detail", []),
        url=meta.get("url", ""),
    )


# ---------------------------------------------------------------------------
# Guidance chunking — one chunk per component
# ---------------------------------------------------------------------------

def _build_guidance_chunks(
    sections: list,
    nid: int,
    meta: dict,
) -> list[PreparedChunk]:
    """Extract guidance chunks: one chunk per component.

    Each key consideration, best practice, or risk/mitigation is a
    self-contained piece of guidance — the natural semantic unit.
    """
    chunks = []

    for section_type in ("key_considerations", "best_practices"):
        sub = _find_subsection(sections, section_type)
        if not sub:
            continue
        components = _safe_list(sub.get("components"))
        if components:
            for idx, comp in enumerate(components):
                title = comp.get("title", "")
                desc = strip_html(comp.get("description"))
                variant_desc = strip_html(comp.get("variantDescription"))
                text = variant_desc if variant_desc else desc
                if title and text:
                    text = f"{title}: {text}"
                elif title:
                    text = title
                chunk = _make_chunk(nid, section_type, idx, text, meta)
                if chunk:
                    chunks.append(chunk)
        else:
            # Fall back to description if no components
            text = strip_html(sub.get("description"))
            chunk = _make_chunk(nid, section_type, 0, text, meta)
            if chunk:
                chunks.append(chunk)

    # Risks & mitigations — one chunk per risk/mitigation pair
    sub = _find_subsection(sections, "risks_and_mitigations")
    if sub:
        for idx, comp in enumerate(_safe_list(sub.get("components"))):
            title = comp.get("title", "")
            risk = strip_html(comp.get("risk", ""))
            mitigation = strip_html(comp.get("mitigation", ""))
            parts = [title] if title else []
            if risk:
                parts.append(f"Risk: {risk}")
            if mitigation:
                parts.append(f"Mitigation: {mitigation}")
            text = "\n".join(parts)
            chunk = _make_chunk(nid, "risks_and_mitigations", idx, text, meta)
            if chunk:
                chunks.append(chunk)

    return chunks


# ---------------------------------------------------------------------------
# Method chunk extraction
# ---------------------------------------------------------------------------

def extract_method_chunks(data: dict, graph_metadata: dict[int, dict]) -> list[PreparedChunk]:
    """Extract all text chunks from a single method entity."""
    nid = data["nid"]
    meta = graph_metadata.get(nid, {"nid": nid, "bundle": "method", "title": data.get("title", "")})
    sections = data.get("sections", [])
    chunks = []

    # what_is_it: subsection description + variant description
    sub = _find_subsection(sections, "what_is_it")
    if sub:
        desc = strip_html(sub.get("description"))
        variant_desc = strip_html(sub.get("variantDescription"))
        text = f"{desc}\n\n{variant_desc}".strip() if variant_desc else desc
        chunk = _make_chunk(nid, "what_is_it", 0, text, meta)
        if chunk:
            chunks.append(chunk)

    # why_do_you_need_it: description + components (all reasons for one method)
    sub = _find_subsection(sections, "why_do_you_need_it")
    if sub:
        desc = strip_html(sub.get("description"))
        parts = [desc] if desc else []
        for comp in _safe_list(sub.get("components")):
            title = comp.get("title", "")
            cdesc = strip_html(comp.get("description"))
            variant_desc = strip_html(comp.get("variantDescription"))
            text = variant_desc if variant_desc else cdesc
            parts.append(f"{title}: {text}" if text else title)
        combined = "\n\n".join(p for p in parts if p)
        chunk = _make_chunk(nid, "why_do_you_need_it", 0, combined, meta)
        if chunk:
            chunks.append(chunk)

    # Guidance chunks — one per component
    chunks.extend(_build_guidance_chunks(sections, nid, meta))

    return chunks


# ---------------------------------------------------------------------------
# Deliverable chunk extraction
# ---------------------------------------------------------------------------

def extract_deliverable_chunks(
    data: dict, graph_metadata: dict[int, dict]
) -> list[PreparedChunk]:
    """Extract all text chunks from a single deliverable entity."""
    nid = data["nid"]
    meta = graph_metadata.get(
        nid, {"nid": nid, "bundle": "deliverable", "title": data.get("title", "")}
    )
    sections = data.get("sections", [])
    chunks = []

    # what_is_it: the "what is this?" description — one chunk
    sub_what = _find_subsection(sections, "what_is_it")
    if sub_what:
        text = strip_html(sub_what.get("description"))
        chunk = _make_chunk(nid, "what_is_it", 0, text, meta)
        if chunk:
            chunks.append(chunk)

    # key_information: each component is a distinct dimension — one chunk each
    sub_key = _find_subsection(sections, "key_information")
    if sub_key:
        for idx, comp in enumerate(_safe_list(sub_key.get("components"))):
            title = comp.get("title", "")
            desc = strip_html(comp.get("description"))
            variant_desc = strip_html(comp.get("variantDescription"))
            text = variant_desc if variant_desc else desc
            if title and text:
                text = f"{title}: {text}"
            elif title:
                text = title
            chunk = _make_chunk(nid, "key_information", idx, text, meta)
            if chunk:
                chunks.append(chunk)

    # why_do_you_need_it: description + components (all reasons = one chunk)
    sub = _find_subsection(sections, "why_do_you_need_it")
    if sub:
        desc = strip_html(sub.get("description"))
        parts = [desc] if desc else []
        for comp in _safe_list(sub.get("components")):
            title = comp.get("title", "")
            cdesc = strip_html(comp.get("description"))
            variant_desc = strip_html(comp.get("variantDescription"))
            text = variant_desc if variant_desc else cdesc
            parts.append(f"{title}: {text}" if text else title)
        combined = "\n\n".join(p for p in parts if p)
        chunk = _make_chunk(nid, "why_do_you_need_it", 0, combined, meta)
        if chunk:
            chunks.append(chunk)

    # what_you_need_to_do: each component is a procedural step — one chunk each
    sub = _find_subsection(sections, "what_you_need_to_do")
    if sub:
        for idx, comp in enumerate(_safe_list(sub.get("components"))):
            title = comp.get("title", "")
            desc = strip_html(comp.get("description"))
            variant_desc = strip_html(comp.get("variantDescription"))
            text = variant_desc if variant_desc else desc
            if title and text:
                text = f"{title}\n\n{text}"
            elif title:
                text = title
            chunk = _make_chunk(nid, "what_you_need_to_do", idx, text, meta)
            if chunk:
                chunks.append(chunk)

    # Guidance chunks — one per component
    chunks.extend(_build_guidance_chunks(sections, nid, meta))

    return chunks


# ---------------------------------------------------------------------------
# Bulk parsing
# ---------------------------------------------------------------------------

def parse_all_methods(
    data_dir: Path, graph_metadata: dict[int, dict]
) -> list[PreparedChunk]:
    """Parse all method JSON files and return prepared chunks."""
    methods_dir = data_dir / "raw" / "methods"
    all_chunks = []
    parsed = 0
    for fp in sorted(methods_dir.glob("*.json")):
        data = load_method_json(fp)
        if data is None:
            continue
        chunks = extract_method_chunks(data, graph_metadata)
        all_chunks.extend(chunks)
        parsed += 1

    logger.info("Parsed %d methods → %d chunks", parsed, len(all_chunks))
    return all_chunks


def parse_all_deliverables(
    data_dir: Path, graph_metadata: dict[int, dict]
) -> list[PreparedChunk]:
    """Parse all deliverable JSON files and return prepared chunks."""
    deliverables_dir = data_dir / "raw" / "deliverables"
    all_chunks = []
    parsed = 0
    for fp in sorted(deliverables_dir.glob("*.json")):
        data = load_deliverable_json(fp)
        if data is None:
            continue
        chunks = extract_deliverable_chunks(data, graph_metadata)
        all_chunks.extend(chunks)
        parsed += 1

    logger.info("Parsed %d deliverables → %d chunks", parsed, len(all_chunks))
    return all_chunks
