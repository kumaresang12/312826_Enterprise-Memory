"""
Neo4j Graph Service for MEM-3081 spike.

Provides connection management and data manipulation for Context Frames.
"""

import os
from neo4j import GraphDatabase
from typing import Any, Dict, List, Tuple


class Neo4jGraphService:
    """Manages Neo4j connection and CRUD operations for Context Frames."""

    def __init__(self, uri: str, user: str, password: str):
        """
        Initialize Neo4j driver.

        Args:
            uri: Neo4j connection URI (e.g., bolt://localhost:7687)
            user: Neo4j username
            password: Neo4j password
        """
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        self._verify_connection()

    def _verify_connection(self):
        """Verify connection to Neo4j is working."""
        try:
            with self.driver.session() as session:
                session.run("RETURN 1").single()
            print("✓ Neo4j connection verified")
        except Exception as e:
            raise RuntimeError(f"Failed to connect to Neo4j: {e}")

    def close(self):
        """Close the Neo4j driver."""
        if self.driver:
            self.driver.close()

    def clear_all(self):
        """Clear all nodes and relationships from the database."""
        with self.driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
        print("✓ Database cleared")

    def create_node(self, label: str, properties: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a node with given label and properties.

        Args:
            label: Node label (e.g., 'Intent', 'Workstream')
            properties: Dictionary of node properties

        Returns:
            Created node properties
        """
        with self.driver.session() as session:

            def tx_func(tx):
                query = f"MERGE (n:{label} {{id: $id}}) SET n += $props RETURN n"
                result = tx.run(query, id=properties.get("id"), props=properties)
                return result.single()[0]

            node = session.execute_write(tx_func)
            return dict(node)

    def create_relationship(
        self, from_id: str, to_id: str, rel_type: str
    ) -> bool:
        """
        Create a relationship between two nodes.

        Args:
            from_id: ID of source node
            to_id: ID of target node
            rel_type: Relationship type (e.g., 'INCLUDES', 'CONSTRAINS')

        Returns:
            True if successful
        """
        with self.driver.session() as session:

            def tx_func(tx):
                query = f"""
                MATCH (a {{id: $from_id}})
                MATCH (b {{id: $to_id}})
                CREATE (a)-[r:{rel_type}]->(b)
                RETURN r
                """
                result = tx.run(query, from_id=from_id, to_id=to_id)
                return result.single() is not None

            return session.execute_write(tx_func)

    def run_query(self, cypher: str, params: Dict[str, Any] = None) -> List[Dict]:
        """
        Execute a Cypher query and return results.

        Args:
            cypher: Cypher query string
            params: Query parameters

        Returns:
            List of result records
        """
        if params is None:
            params = {}

        with self.driver.session() as session:

            def tx_func(tx):
                result = tx.run(cypher, params)
                return [dict(record) for record in result]

            return session.execute_read(tx_func)

    def get_node_count(self) -> int:
        """Get total count of nodes in database."""
        with self.driver.session() as session:

            def tx_func(tx):
                result = tx.run("MATCH (n) RETURN count(n) as count")
                return result.single()["count"]

            return session.execute_read(tx_func)

    def get_relationship_count(self) -> int:
        """Get total count of relationships in database."""
        with self.driver.session() as session:

            def tx_func(tx):
                result = tx.run("MATCH ()-[r]->() RETURN count(r) as count")
                return result.single()["count"]

            return session.execute_read(tx_func)
