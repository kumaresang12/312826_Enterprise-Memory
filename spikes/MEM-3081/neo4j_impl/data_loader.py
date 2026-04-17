"""
Data loader for Neo4j implementation.

Loads Context Frames from sample_data into Neo4j graph.
"""

from neo4j_impl.graph_service import Neo4jGraphService
from common.sample_data import CONTEXT_FRAMES, RELATIONSHIPS


def load_context_frames(service: Neo4jGraphService):
    """
    Load all Context Frame nodes into Neo4j.

    Args:
        service: Neo4jGraphService instance
    """
    print("\n📦 Loading Context Frames into Neo4j...")
    for frame in CONTEXT_FRAMES:
        service.create_node(frame["type"], frame)
        print(f"  ✓ Created {frame['type']}: {frame['name']}")
    print(f"✓ Loaded {len(CONTEXT_FRAMES)} ContextFrame nodes")


def load_relationships(service: Neo4jGraphService):
    """
    Load all relationships into Neo4j.

    Args:
        service: Neo4jGraphService instance
    """
    print("\n🔗 Loading relationships into Neo4j...")
    for from_id, to_id, rel_type in RELATIONSHIPS:
        service.create_relationship(from_id, to_id, rel_type)
        print(f"  ✓ Created {rel_type}: {from_id} → {to_id}")
    print(f"✓ Loaded {len(RELATIONSHIPS)} relationships")


def load_all(service: Neo4jGraphService):
    """
    Load all data into Neo4j.

    Args:
        service: Neo4jGraphService instance
    """
    print("\n" + "=" * 60)
    print("NEO4J DATA LOADER")
    print("=" * 60)

    # Clear existing data
    service.clear_all()

    # Load nodes
    load_context_frames(service)

    # Load relationships
    load_relationships(service)

    # Print summary
    print(f"\n📊 Final counts:")
    print(f"  Nodes: {service.get_node_count()}")
    print(f"  Relationships: {service.get_relationship_count()}")
