"""
Shared ContextFrame dataset for MEM-3081 spike.

Based on insurance transformation context from the PDF.
Used by both Neo4j and Mem0+Milvus implementations to ensure fair comparison.
"""

# Context Frame nodes (15 total)
CONTEXT_FRAMES = [
    {
        "id": "intent-1",
        "name": "Digital Insurance Transformation",
        "type": "Intent",
        "description": "Strategic initiative to modernize digital capabilities for an insurance carrier",
        "tags": ["insurance", "transformation", "strategic"],
    },
    {
        "id": "ws-1",
        "name": "Core Systems Modernization",
        "type": "Workstream",
        "description": "Modernize and upgrade existing core insurance systems from legacy platforms",
        "tags": ["core", "legacy", "modernization"],
    },
    {
        "id": "ws-2",
        "name": "Claims Processing Modernization",
        "type": "Workstream",
        "description": "Improve claims handling speed and customer experience through modernization",
        "tags": ["claims", "cx", "processing"],
    },
    {
        "id": "ws-3",
        "name": "Data & Analytics Transformation",
        "type": "Workstream",
        "description": "Enable data-driven decision making across the enterprise",
        "tags": ["data", "analytics", "intelligence"],
    },
    {
        "id": "ws-4",
        "name": "Regulatory & Risk Compliance",
        "type": "Workstream",
        "description": "Ensure compliance with regulatory mandates and manage risk exposure",
        "tags": ["regulatory", "risk", "compliance"],
    },
    {
        "id": "ws-5",
        "name": "Operating Model & Governance",
        "type": "Workstream",
        "description": "Define new operating model and governance structure",
        "tags": ["governance", "operations", "structure"],
    },
    {
        "id": "cap-1",
        "name": "FNOL Automation",
        "type": "Capability",
        "description": "First Notice of Loss automation for faster claims initiation",
        "tags": ["claims", "automation", "fnol"],
    },
    {
        "id": "cap-2",
        "name": "Claims Adjudication Engine",
        "type": "Capability",
        "description": "AI-powered claims decisioning and adjudication engine",
        "tags": ["claims", "ai", "decisioning"],
    },
    {
        "id": "cap-3",
        "name": "Policy Administration System",
        "type": "Capability",
        "description": "Core policy management system for policy lifecycle management",
        "tags": ["policy", "core", "legacy"],
    },
    {
        "id": "cap-4",
        "name": "Billing & Premium Management",
        "type": "Capability",
        "description": "Premium billing and collection system modernization",
        "tags": ["billing", "finance", "premium"],
    },
    {
        "id": "cap-5",
        "name": "Legacy Core Integration Layer",
        "type": "Capability",
        "description": "API abstraction layer over existing legacy core systems",
        "tags": ["integration", "api", "legacy"],
    },
    {
        "id": "dec-1",
        "name": "Prioritize Claims Processing as Wave 1",
        "type": "Decision",
        "description": "Strategic decision to prioritize claims processing modernization in first wave based on ROI and customer impact",
        "tags": ["decision", "priority", "claims"],
    },
    {
        "id": "con-1",
        "name": "PII Data Residency Requirements",
        "type": "Constraint",
        "description": "Claims data must comply with PII data residency and regulatory requirements",
        "tags": ["constraint", "pii", "regulatory"],
    },
    {
        "id": "con-2",
        "name": "Existing Guidewire Core Platform",
        "type": "Constraint",
        "description": "No greenfield build allowed - must modernize existing Guidewire-based core platform",
        "tags": ["constraint", "guidewire", "legacy"],
    },
    {
        "id": "art-1",
        "name": "3-Wave Modernization Roadmap",
        "type": "Artifact",
        "description": "Executive roadmap for three-wave digital transformation with phased execution plan",
        "tags": ["artifact", "roadmap", "deliverable"],
    },
]

# Relationships (for Neo4j only)
# Format: (from_id, to_id, relationship_type)
RELATIONSHIPS = [
    # Intent decomposes into workstreams
    ("intent-1", "ws-1", "DECOMPOSES_INTO"),
    ("intent-1", "ws-2", "DECOMPOSES_INTO"),
    ("intent-1", "ws-3", "DECOMPOSES_INTO"),
    ("intent-1", "ws-4", "DECOMPOSES_INTO"),
    ("intent-1", "ws-5", "DECOMPOSES_INTO"),
    # Workstreams include capabilities
    ("ws-1", "cap-1", "INCLUDES"),
    ("ws-1", "cap-2", "INCLUDES"),
    ("ws-1", "cap-3", "INCLUDES"),
    ("ws-1", "cap-4", "INCLUDES"),
    ("ws-1", "cap-5", "INCLUDES"),
    # Decision applies to capabilities
    ("dec-1", "cap-1", "APPLIES_TO"),
    ("dec-1", "cap-2", "APPLIES_TO"),
    # Constraints constrain capabilities
    ("con-1", "cap-1", "CONSTRAINS"),
    ("con-1", "cap-2", "CONSTRAINS"),
    ("con-2", "cap-3", "CONSTRAINS"),
    ("con-2", "cap-4", "CONSTRAINS"),
    ("con-2", "cap-5", "CONSTRAINS"),
    # Artifact derived from workstreams
    ("art-1", "ws-1", "DERIVED_FROM"),
    ("art-1", "ws-2", "DERIVED_FROM"),
    ("art-1", "ws-3", "DERIVED_FROM"),
    # Artifact influenced by decision
    ("art-1", "dec-1", "INFLUENCED_BY"),
]
