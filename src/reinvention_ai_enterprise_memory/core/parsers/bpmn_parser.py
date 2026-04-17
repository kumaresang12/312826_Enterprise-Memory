"""BPMN document parser for Business Process Model and Notation files."""

import logging
import xml.etree.ElementTree as ET
from typing import Optional

import defusedxml.ElementTree as SafeET

from src.reinvention_ai_enterprise_memory.core.parsers.base_parser import BaseDocumentParser

logger = logging.getLogger(__name__)

# BPMN 2.0 namespace
BPMN_NS = "http://www.omg.org/spec/BPMN/20100524/MODEL"


class BPMNDocumentParser(BaseDocumentParser):
    """
    Document parser for BPMN (Business Process Model and Notation) XML files.

    Extracts structured, human-readable text from BPMN 2.0 XML definitions
    using only the Python standard library (xml.etree.ElementTree).

    Extracted elements:
    - Processes (name / id)
    - Lanes (roles / swim-lanes)
    - Tasks, sub-processes, call activities
    - Gateways (exclusive, parallel, inclusive, event-based)
    - Start / end / intermediate events
    - Sequence flows with optional condition labels
    - Participants and collaborations
    """

    SUPPORTED_EXTENSIONS = {"bpmn"}

    # BPMN element tag → human-readable label (local names without namespace)
    _ELEMENT_LABELS = {
        "task": "Task",
        "userTask": "User Task",
        "serviceTask": "Service Task",
        "scriptTask": "Script Task",
        "sendTask": "Send Task",
        "receiveTask": "Receive Task",
        "manualTask": "Manual Task",
        "businessRuleTask": "Business Rule Task",
        "subProcess": "Sub-Process",
        "callActivity": "Call Activity",
        "exclusiveGateway": "Exclusive Gateway",
        "parallelGateway": "Parallel Gateway",
        "inclusiveGateway": "Inclusive Gateway",
        "eventBasedGateway": "Event-Based Gateway",
        "complexGateway": "Complex Gateway",
        "startEvent": "Start Event",
        "endEvent": "End Event",
        "intermediateCatchEvent": "Intermediate Catch Event",
        "intermediateThrowEvent": "Intermediate Throw Event",
        "boundaryEvent": "Boundary Event",
    }

    def __init__(self, **_):
        """Initialize BPMN parser."""
        pass

    # ------------------------------------------------------------------
    # BaseDocumentParser interface
    # ------------------------------------------------------------------

    def parse(self, file_bytes: bytes, filename: str, **kwargs) -> str:
        """
        Parse a BPMN XML file and return structured text.

        Args:
            file_bytes: Raw bytes of the BPMN file.
            filename:   Original filename.

        Returns:
            Human-readable text representation of the BPMN process.

        Raises:
            ValueError: If the file type is unsupported or XML parsing fails.
        """
        if not self.supports_file_type(filename):
            raise ValueError(
                f"Unsupported file type for BPMN parser: {filename}. "
                f"Supported: {', '.join(self.SUPPORTED_EXTENSIONS)}"
            )

        try:
            xml_text = file_bytes.decode("utf-8", errors="ignore")
            root = SafeET.fromstring(xml_text)
        except ET.ParseError as exc:
            raise ValueError(f"Failed to parse BPMN XML in {filename}: {exc}") from exc

        sections: list[str] = []

        # --- Collaboration / Participants ---------------------------------
        participants = self._extract_participants(root)
        if participants:
            sections.append("Participants:\n" + "\n".join(f"  - {p}" for p in participants))

        # --- Processes ----------------------------------------------------
        processes = root.findall(f".//{{{BPMN_NS}}}process")
        if not processes:
            # Fallback: try without namespace (some exporters omit it)
            processes = root.findall(".//process")

        for proc in processes:
            sections.append(self._extract_process(proc, root))

        if not sections:
            # Last resort: return raw text content stripped of XML tags
            logger.warning("No BPMN process elements found in %s; falling back to raw text extraction", filename)
            return self._fallback_text(root)

        return "\n\n".join(s for s in sections if s)

    def supports_file_type(self, filename: str) -> bool:
        ext = self.get_file_extension(filename)
        return ext in self.SUPPORTED_EXTENSIONS

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _extract_participants(self, root: ET.Element) -> list[str]:
        """Extract participant names from <collaboration>."""
        participants: list[str] = []
        for collab in root.iter(f"{{{BPMN_NS}}}collaboration"):
            for part in collab.iter(f"{{{BPMN_NS}}}participant"):
                name = part.get("name") or part.get("id", "Unnamed Participant")
                participants.append(name)
        if not participants:
            # Fallback: try without namespace
            for collab in root.iter("collaboration"):
                for part in collab.iter("participant"):
                    name = part.get("name") or part.get("id", "Unnamed Participant")
                    participants.append(name)
        return participants

    def _extract_process(self, proc: ET.Element, root: ET.Element) -> str:
        """Build a human-readable description for a single <process>."""
        lines: list[str] = []
        proc_name = proc.get("name") or proc.get("id", "Unnamed Process")
        lines.append(f"Process: {proc_name}")

        # Lanes (roles / swim-lanes)
        lanes = self._extract_lanes(proc)
        if lanes:
            lines.append("  Roles / Lanes:")
            for lane_name, node_refs in lanes.items():
                if node_refs:
                    lines.append(f"    - {lane_name} (handles {len(node_refs)} element(s))")
                else:
                    lines.append(f"    - {lane_name}")

        # Build id→name lookup for flow resolution
        id_name_map: dict[str, str] = {}

        # Flow elements (tasks, gateways, events) — use iter() to include
        # elements nested inside subProcess / callActivity.
        lines.append("  Elements:")
        for child in proc.iter():
            local = self._local_tag(child)
            label = self._ELEMENT_LABELS.get(local)
            if label:
                elem_name = child.get("name") or child.get("id", "")
                id_name_map[child.get("id", "")] = elem_name or label
                lane_assignment = self._lane_for_element(lanes, child.get("id", ""))
                lane_info = f" [{lane_assignment}]" if lane_assignment else ""
                lines.append(f"    - {label}: {elem_name}{lane_info}")

        # Sequence flows
        flows = list(proc.iter(f"{{{BPMN_NS}}}sequenceFlow"))
        if not flows:
            flows = list(proc.iter("sequenceFlow"))

        if flows:
            lines.append("  Sequence Flows:")
            for flow in flows:
                src_id = flow.get("sourceRef", "")
                tgt_id = flow.get("targetRef", "")
                src_name = id_name_map.get(src_id, src_id)
                tgt_name = id_name_map.get(tgt_id, tgt_id)
                flow_label = flow.get("name", "")
                arrow = f" --[{flow_label}]--> " if flow_label else " --> "
                lines.append(f"    {src_name}{arrow}{tgt_name}")

        return "\n".join(lines)

    def _extract_lanes(self, proc: ET.Element) -> dict[str, list[str]]:
        """Return {lane_name: [flowNodeRef ids]}."""
        lanes: dict[str, list[str]] = {}
        for lane_set in proc.iter(f"{{{BPMN_NS}}}laneSet"):
            for lane in lane_set.iter(f"{{{BPMN_NS}}}lane"):
                name = lane.get("name") or lane.get("id", "Unnamed Lane")
                refs = [ref.text for ref in lane.iter(f"{{{BPMN_NS}}}flowNodeRef") if ref.text]
                lanes[name] = refs
        if not lanes:
            # Fallback: try without namespace
            for lane_set in proc.iter("laneSet"):
                for lane in lane_set.iter("lane"):
                    name = lane.get("name") or lane.get("id", "Unnamed Lane")
                    refs = [ref.text for ref in lane.iter("flowNodeRef") if ref.text]
                    lanes[name] = refs
        return lanes

    @staticmethod
    def _lane_for_element(lanes: dict[str, list[str]], element_id: str) -> Optional[str]:
        """Find which lane an element belongs to."""
        for lane_name, refs in lanes.items():
            if element_id in refs:
                return lane_name
        return None

    @staticmethod
    def _local_tag(element: ET.Element) -> str:
        """Strip namespace from an XML tag, returning only the local name."""
        tag = element.tag
        if "}" in tag:
            return tag.split("}", 1)[1]
        return tag

    def _fallback_text(self, root: ET.Element) -> str:
        """Extract all text content from the XML tree as a last resort."""
        parts: list[str] = []
        for elem in root.iter():
            if elem.text and elem.text.strip():
                parts.append(elem.text.strip())
            name = elem.get("name")
            if name:
                parts.append(name)
        return "\n".join(parts)
