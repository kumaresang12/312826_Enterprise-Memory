"""
Graph traversal queries for Neo4j implementation.

Each query includes timing measurement and returns results with latency.
"""

import time
from typing import Dict, Any, List, Tuple
from neo4j_impl.graph_service import Neo4jGraphService


def find_capabilities_under_workstream(
    service: Neo4jGraphService, name: str
) -> Tuple[List[Dict[str, Any]], float]:
    """
    Find all capabilities under a specific workstream.

    Query: MATCH (ws:Workstream {name:$name})-[:INCLUDES]->(cap:Capability)
    RETURN cap

    Args:
        service: Neo4jGraphService instance
        name: Workstream name to search

    Returns:
        Tuple of (results list, elapsed time in ms)
    """
    cypher = """
    MATCH (ws:Workstream {name: $name})-[:INCLUDES]->(cap:Capability)
    RETURN cap.id as id, cap.name as name, cap.description as description
    """

    start = time.perf_counter()
    results = service.run_query(cypher, {"name": name})
    elapsed = (time.perf_counter() - start) * 1000

    return results, elapsed


def find_constraints_for_node(
    service: Neo4jGraphService, name: str
) -> Tuple[List[Dict[str, Any]], float]:
    """
    Find all constraints that apply to a specific node.

    Query: MATCH (c:Constraint)-[:CONSTRAINS]->(n {name:$name})
    RETURN c

    Args:
        service: Neo4jGraphService instance
        name: Node name to search

    Returns:
        Tuple of (results list, elapsed time in ms)
    """
    cypher = """
    MATCH (c:Constraint)-[:CONSTRAINS]->(n {name: $name})
    RETURN c.id as id, c.name as name, c.description as description
    """

    start = time.perf_counter()
    results = service.run_query(cypher, {"name": name})
    elapsed = (time.perf_counter() - start) * 1000

    return results, elapsed


def trace_artifact_lineage(
    service: Neo4jGraphService, name: str
) -> Tuple[List[Dict[str, Any]], float]:
    """
    Trace artifact lineage - find all sources that influenced the artifact.

    Query: MATCH p=(a:Artifact {name:$name})-[:DERIVED_FROM|INFLUENCED_BY*1..3]->(s)
    RETURN DISTINCT s

    Args:
        service: Neo4jGraphService instance
        name: Artifact name to trace

    Returns:
        Tuple of (results list, elapsed time in ms)
    """
    cypher = """
    MATCH p=(a:Artifact {name: $name})-[:DERIVED_FROM|INFLUENCED_BY*1..3]->(s)
    RETURN DISTINCT s.id as id, s.name as name, s.type as type
    """

    start = time.perf_counter()
    results = service.run_query(cypher, {"name": name})
    elapsed = (time.perf_counter() - start) * 1000

    return results, elapsed


def traverse_related_context(
    service: Neo4jGraphService, name: str, depth: int = 3
) -> Tuple[List[Dict[str, Any]], float]:
    """
    Find all context frames related to a starting node within depth limit.

    Query: MATCH p=(start {name:$name})-[*1..depth]->(node)
    RETURN DISTINCT node

    Args:
        service: Neo4jGraphService instance
        name: Starting node name
        depth: Maximum traversal depth

    Returns:
        Tuple of (results list, elapsed time in ms)
    """
    cypher = f"""
    MATCH p=(start {{name: $name}})-[*1..{depth}]->(node)
    RETURN DISTINCT node.id as id, node.name as name, node.type as type
    """

    start = time.perf_counter()
    results = service.run_query(cypher, {"name": name})
    elapsed = (time.perf_counter() - start) * 1000

    return results, elapsed


def find_intersection_queries(
    service: Neo4jGraphService,
) -> Tuple[List[Dict[str, Any]], float]:
    """
    Find capabilities that have both decisions and constraints.

    This is an advanced intersection query showing Neo4j's strength.

    Query: MATCH (d:Decision)-[:APPLIES_TO]->(cap:Capability)<-[:CONSTRAINS]-(c:Constraint)
    RETURN cap, COLLECT(d.name) as decisions, COLLECT(c.name) as constraints

    Returns:
        Tuple of (results list, elapsed time in ms)
    """
    cypher = """
    MATCH (d:Decision)-[:APPLIES_TO]->(cap:Capability)<-[:CONSTRAINS]-(c:Constraint)
    RETURN DISTINCT cap.id as id, cap.name as name,
           COLLECT(DISTINCT d.name) as decisions,
           COLLECT(DISTINCT c.name) as constraints
    """

    start = time.perf_counter()
    results = service.run_query(cypher)
    elapsed = (time.perf_counter() - start) * 1000

    return results, elapsed
