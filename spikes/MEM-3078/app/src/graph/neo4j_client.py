from __future__ import annotations

from neo4j import AsyncGraphDatabase

from src.config import settings


class Neo4jJourneyClient:
    def __init__(self) -> None:
        self.driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
        )

    async def initialize(self) -> None:
        async with self.driver.session() as session:
            await session.run("CREATE CONSTRAINT tenant_id_unique IF NOT EXISTS FOR (t:Tenant) REQUIRE t.id IS UNIQUE")
            await session.run("CREATE CONSTRAINT project_id_unique IF NOT EXISTS FOR (p:Project) REQUIRE p.id IS UNIQUE")
            await session.run("CREATE CONSTRAINT step_id_unique IF NOT EXISTS FOR (s:JourneyStep) REQUIRE s.id IS UNIQUE")
            await self._seed_graph(session)

    async def _seed_graph(self, session) -> None:
        await session.run(
            """
            MERGE (t:Tenant {id: $tenant_id})
            MERGE (p:Project {id: $project_id})
            MERGE (p)-[:BELONGS_TO]->(t)

            MERGE (s1:JourneyStep {id: $project_id + '-step-1'})
            SET s1.sequence = 1,
                s1.title = 'Kickoff and scope alignment',
                s1.summary = 'Established scope boundaries and agreed acceptance checkpoints.'

            MERGE (s2:JourneyStep {id: $project_id + '-step-2'})
            SET s2.sequence = 2,
                s2.title = 'Data ingestion validation',
                s2.summary = 'Validated mandatory fields and ingestion stability under retries.'

            MERGE (s3:JourneyStep {id: $project_id + '-step-3'})
            SET s3.sequence = 3,
                s3.title = 'Planning optimization pass',
                s3.summary = 'Improved context merge and reduced bottlenecks in retrieval path.'

            MERGE (s1)-[:FOR_PROJECT]->(p)
            MERGE (s2)-[:FOR_PROJECT]->(p)
            MERGE (s3)-[:FOR_PROJECT]->(p)
            MERGE (s1)-[:NEXT]->(s2)
            MERGE (s2)-[:NEXT]->(s3)
            """,
            tenant_id="tenant-a",
            project_id="project-1",
        )

    async def lookup_journey(self, tenant_id: str, project_id: str) -> dict:
        query = """
        MATCH (t:Tenant {id: $tenant_id})<-[:BELONGS_TO]-(p:Project {id: $project_id})
        OPTIONAL MATCH (s:JourneyStep)-[:FOR_PROJECT]->(p)
        WITH t, p, s
        ORDER BY s.sequence ASC
        RETURN
            t.id AS tenant_id,
            p.id AS project_id,
            collect(
                CASE
                    WHEN s IS NULL THEN NULL
                    ELSE {
                        step_id: s.id,
                        sequence: s.sequence,
                        title: s.title,
                        summary: s.summary
                    }
                END
            ) AS raw_steps
        """
        async with self.driver.session() as session:
            record = await session.run(query, tenant_id=tenant_id, project_id=project_id)
            row = await record.single()
            if row is None:
                return {"tenant_id": tenant_id, "project_id": project_id, "journey": []}

            steps = [s for s in row["raw_steps"] if s is not None]
            return {
                "tenant_id": row["tenant_id"],
                "project_id": row["project_id"],
                "journey": steps,
            }

    async def close(self) -> None:
        await self.driver.close()
