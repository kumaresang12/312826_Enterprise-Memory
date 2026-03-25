"""Parse Standard Approach JSON files."""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from html_utils import strip_html

log = logging.getLogger(__name__)


@dataclass
class Deliverable:
    nid: int
    title: str
    summary: str  # plain text, stripped from HTML


@dataclass
class Method:
    nid: int
    title: str
    is_variant: bool
    deliverables: list[Deliverable]
    stage_name: str | None = None


@dataclass
class Phase:
    name: str
    tid: int
    methods: list[Method]


@dataclass
class StandardApproach:
    title: str
    slug: str  # filename stem, used as identifier
    nid: int
    what_is_it: str
    why_do_you_need_it: str
    when_to_use_it: str
    phases: list[Phase]
    method_count: int = 0
    unique_method_nids: set[int] = field(default_factory=set)

    def __post_init__(self):
        self.method_count = sum(len(p.methods) for p in self.phases)
        self.unique_method_nids = {m.nid for p in self.phases for m in p.methods}


def _extract_description_by_type(sections: list[dict], type_key: str) -> str:
    """Find a subsection by type and return its description as plain text."""
    for sub in sections:
        if sub.get("type") == type_key:
            return strip_html(sub.get("description", ""))
    return ""


def _parse_deliverables(raw_deliverables: list[dict]) -> list[Deliverable]:
    return [
        Deliverable(
            nid=d["nid"],
            title=d.get("title", ""),
            summary=strip_html(d.get("summary", "")),
        )
        for d in raw_deliverables
        if d.get("nid")
    ]


def _parse_methods(raw_methods: list[dict]) -> list[Method]:
    return [
        Method(
            nid=m["nid"],
            title=m.get("title", ""),
            is_variant=m.get("isVariant", False),
            stage_name=m.get("startStageName"),
            deliverables=_parse_deliverables(m.get("deliverables", [])),
        )
        for m in raw_methods
        if m.get("nid")
    ]


def parse_sa(filepath: Path) -> StandardApproach | None:
    """Parse a single SA JSON file into a StandardApproach."""
    try:
        data = json.loads(filepath.read_text(encoding="utf-8"))
        rd = data["responseData"]["data"]

        top_sections = rd.get("sections", [])
        if not top_sections:
            log.warning("No sections in %s", filepath.name)
            return None

        subsections = top_sections[0].get("sections", [])

        # Find methodsWithPhase — it's in the subsection with type "standard_approach_method_library"
        methods_with_phase = []
        for sub in subsections:
            if sub.get("type") == "standard_approach_method_library":
                methods_with_phase = sub.get("methodsWithPhase", [])
                break

        phases = [
            Phase(
                name=entry["phase"]["text"],
                tid=entry["phase"]["tid"],
                methods=_parse_methods(entry.get("methods", [])),
            )
            for entry in methods_with_phase
            if entry.get("phase", {}).get("text")
        ]

        return StandardApproach(
            title=rd["title"],
            slug=filepath.stem,
            nid=rd.get("nid", 0),
            what_is_it=_extract_description_by_type(subsections, "what_is_it_v2"),
            why_do_you_need_it=_extract_description_by_type(subsections, "why_do_you_need_it_v3"),
            when_to_use_it=_extract_description_by_type(subsections, "when_to_use_it"),
            phases=phases,
        )
    except (json.JSONDecodeError, KeyError) as e:
        log.error("Failed to parse SA %s: %s", filepath.name, e)
        return None


def parse_all_sas(sa_dir: Path) -> list[StandardApproach]:
    """Parse all SA JSON files in a directory."""
    files = sorted(sa_dir.glob("*.json"))
    log.info("Parsing %d SA JSON files from %s", len(files), sa_dir)

    results = []
    for fp in files:
        sa = parse_sa(fp)
        if sa:
            results.append(sa)

    log.info("Parsed %d Standard Approaches", len(results))
    return results
