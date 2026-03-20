"""SA ground truth extraction and natural-language query generation.

Each Standard Approach serves as a ground truth test case: we know exactly
which methods, groups, phases, and deliverables it contains.
"""

import logging
from dataclasses import dataclass, field

import networkx as nx

from src.services.graph_service import (
    get_sa_cross_cutting_nids,
    get_sa_deliverable_nids,
    get_sa_method_groups,
    get_sa_method_nids,
    get_sa_phases,
    get_sa_variant_nids,
    get_all_sa_titles,
)

logger = logging.getLogger(__name__)


@dataclass
class SAGroundTruth:
    sa_title: str
    method_nids: set[int] = field(default_factory=set)
    method_groups: set[str] = field(default_factory=set)
    phases: dict[str, list[int]] = field(default_factory=dict)
    deliverable_nids: set[int] = field(default_factory=set)
    cross_cutting_nids: set[int] = field(default_factory=set)
    variant_nids: set[int] = field(default_factory=set)


def extract_ground_truth(G: nx.MultiDiGraph, sa_title: str) -> SAGroundTruth:
    """Extract complete ground truth for a single SA."""
    return SAGroundTruth(
        sa_title=sa_title,
        method_nids=get_sa_method_nids(G, sa_title),
        method_groups=get_sa_method_groups(G, sa_title),
        phases=get_sa_phases(G, sa_title),
        deliverable_nids=get_sa_deliverable_nids(G, sa_title),
        cross_cutting_nids=get_sa_cross_cutting_nids(G, sa_title),
        variant_nids=get_sa_variant_nids(G, sa_title),
    )


def extract_all_ground_truths(
    G: nx.MultiDiGraph,
) -> dict[str, SAGroundTruth]:
    """Extract ground truth for all 27 Standard Approaches."""
    truths = {}
    for title in get_all_sa_titles(G):
        truths[title] = extract_ground_truth(G, title)
    logger.info("Extracted ground truth for %d SAs", len(truths))
    return truths


# ---------------------------------------------------------------------------
# Natural-language queries for each SA
# ---------------------------------------------------------------------------

_SA_QUERIES: dict[str, str] = {
    "Application Managed Services": (
        "We need to set up managed services for an existing application portfolio. "
        "The engagement covers service transition, steady-state operations, and "
        "continuous improvement of application support."
    ),
    "Application Migration & Modernization for Rehosting": (
        "We are migrating a portfolio of legacy applications to the cloud using a "
        "lift-and-shift rehosting approach with minimal code changes."
    ),
    "Application Migration & Modernization for Replatforming": (
        "We are migrating applications to the cloud with replatforming — making "
        "targeted optimizations to leverage cloud-native services while preserving "
        "core application logic."
    ),
    "Art of Reinvention (Continuously Evolving)": (
        "We are driving a continuous reinvention programme that transforms business "
        "operations through iterative innovation cycles, evolving capabilities over "
        "time rather than a single big-bang transformation."
    ),
    "Continuous Threat Exposure Management (CTEM) (Pre-Release)": (
        "We need to establish a continuous threat exposure management programme that "
        "identifies, prioritizes, and remediates security vulnerabilities and attack "
        "surface exposures on an ongoing basis."
    ),
    "Cost & Productivity Reinvention": (
        "We are launching a cost and productivity reinvention initiative to "
        "fundamentally reshape operating costs and improve workforce productivity "
        "through process optimization and technology enablement."
    ),
    "Custom Software Development": (
        "We are building a custom software application using a waterfall delivery "
        "approach with defined phases for requirements, design, build, test, and "
        "deployment."
    ),
    "Custom Software Development Agile": (
        "We are building a custom software application using agile methodology with "
        "iterative sprints, continuous integration, and incremental delivery."
    ),
    "Data Platform Migration Rehosting": (
        "We are migrating our data platform infrastructure to the cloud using a "
        "rehosting strategy, moving databases and data services with minimal "
        "architectural changes."
    ),
    "Data Platform Migration Replatforming": (
        "We are migrating our data platform to the cloud with replatforming, "
        "adopting cloud-native data services and optimizing the data architecture "
        "while preserving existing data models."
    ),
    "Data Platform Modernization": (
        "We are modernizing our entire data platform — redesigning the data "
        "architecture, implementing modern data engineering practices, and building "
        "a cloud-native analytics foundation."
    ),
    "Dynamics 365 ERP Implementation (Pre-Release)": (
        "We are implementing Microsoft Dynamics 365 ERP across finance, supply chain, "
        "and operations modules with configuration, customization, data migration, "
        "and organizational change management."
    ),
    "Generative AI Agent Delivery": (
        "We are building and deploying generative AI agents that automate business "
        "processes, including agent design, prompt engineering, integration, testing, "
        "and responsible AI governance."
    ),
    "Identity Security (Pre-Release)": (
        "We are implementing an identity security programme covering identity "
        "governance, access management, privileged access, and identity threat "
        "detection across the enterprise."
    ),
    "Infrastructure Managed Services": (
        "We are establishing managed services for infrastructure operations — "
        "covering server, network, storage, and cloud infrastructure monitoring, "
        "patching, and optimization."
    ),
    "Infrastructure Vulnerability Management (Pre-Release)": (
        "We need to build an infrastructure vulnerability management capability "
        "that scans, assesses, prioritizes, and remediates vulnerabilities across "
        "servers, networks, and cloud infrastructure."
    ),
    "Journey to Reinvented Operations": (
        "We are transforming business operations end-to-end — redesigning processes, "
        "implementing automation, and establishing a new target operating model for "
        "sustained operational excellence."
    ),
    "Manufacturing Execution Systems": (
        "We are implementing a Manufacturing Execution System (MES) to digitize "
        "shop floor operations, including production scheduling, quality control, "
        "equipment integration, and real-time manufacturing analytics."
    ),
    "Operations Managed Services (Pre-Release)": (
        "We are setting up managed services for business operations — covering "
        "process execution, exception handling, SLA management, and continuous "
        "process improvement."
    ),
    "Oracle Fusion Transformation (Pre-Release)": (
        "We are implementing Oracle Fusion Cloud applications for finance, HR, "
        "and supply chain with configuration, data migration, integration, and "
        "organizational change management."
    ),
    "Product Lifecycle Management (PLM) Transformation (Alpha Release)": (
        "We are transforming product lifecycle management — implementing PLM software "
        "to manage product data, engineering changes, and collaboration from concept "
        "through manufacturing and service."
    ),
    "Responsible AI (Pre-Release)": (
        "We are establishing a responsible AI governance framework covering AI ethics, "
        "bias detection, explainability, regulatory compliance, and AI risk management "
        "across the organization's AI portfolio."
    ),
    "SAP Core": (
        "We are implementing SAP S/4HANA with core modules for finance, materials "
        "management, and logistics, including blueprinting, configuration, data "
        "migration, integration, testing, and go-live support."
    ),
    "Salesforce Value Transformation Delivery": (
        "We are implementing Salesforce across sales, service, and marketing clouds "
        "with configuration, customization, data migration, integration, and user "
        "adoption to drive business value transformation."
    ),
    "Transformation Strategy & Integrated Roadmap": (
        "We are defining a transformation strategy and building an integrated roadmap "
        "that sequences initiatives across technology, process, and people dimensions "
        "to achieve target-state business outcomes."
    ),
    "Unified Approach for Managed Services": (
        "We are establishing a unified managed services model that spans application, "
        "infrastructure, and operations — with shared governance, tooling, and "
        "continuous improvement across service towers."
    ),
    "eCommerce Implementation": (
        "We are implementing an eCommerce platform covering storefront design, "
        "product catalog, payment integration, order management, and omnichannel "
        "customer experience."
    ),
}


def build_sa_query(sa_title: str) -> str:
    """Return a natural-language query for a Standard Approach.

    The query describes the engagement without naming the SA.
    """
    query = _SA_QUERIES.get(sa_title)
    if query is None:
        logger.warning("No query defined for SA: %s — using title as query", sa_title)
        return f"We need to deliver an engagement for: {sa_title}"
    return query


def get_all_sa_queries() -> dict[str, str]:
    """Return {sa_title: query} for all defined SAs."""
    return dict(_SA_QUERIES)
