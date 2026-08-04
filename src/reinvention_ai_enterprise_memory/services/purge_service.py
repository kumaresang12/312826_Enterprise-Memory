"""Purge service for project-init and RAG collections."""

from __future__ import annotations

import logging
import os
from datetime import datetime

from sqlalchemy import text
from src.reinvention_ai_enterprise_memory.config.database import APP_DB_SCHEMA, SessionLocal
from src.reinvention_ai_enterprise_memory.config.purge_configs import (
    PurgeSettings,
    compute_project_cutoff_utc_naive,
    resolve_purge_timezone,
)
from src.reinvention_ai_enterprise_memory.core.adapters.milvus_adapter import (
    get_milvus_adapter,
)
from src.reinvention_ai_enterprise_memory.repositories.project_repository import (
    ProjectRepository,
)
from src.reinvention_ai_enterprise_memory.utils.retrieval_utils import resolve_collection_name

logger = logging.getLogger(__name__)


class PurgeService:
    """One-shot purge service for project-init collections."""

    def __init__(self, config: PurgeSettings):
        self.config = config
        self.project_repo = ProjectRepository()
        self.milvus = get_milvus_adapter()
        self.db = SessionLocal()

    def run_purge_once(self) -> dict:
        started_at = datetime.utcnow().isoformat()
        summary = {
            "target_type": "project_and_rag",
            "timezone": self.config.timezone_name,
            "dry_run": self.config.dry_run,
            "project_candidate_count": 0,
            "project_purged_count": 0,
            "rag_candidate_count": 0,
            "rag_latest_candidate_count": 0,
            "rag_non_latest_candidate_count": 0,
            "rag_purged_count": 0,
            "rag_latest_purged_count": 0,
            "rag_non_latest_purged_count": 0,
            "total_candidate_count": 0,
            "total_purged_count": 0,
            "skipped_count": 0,
            "error_count": 0,
            "started_at": started_at,
            "ended_at": None,
            "lock_acquired": False,
        }

        try:
            if not self.config.enabled:
                logger.info("Purge job is disabled by PURGE_JOB_ENABLED=false")
                summary["ended_at"] = datetime.utcnow().isoformat()
                return summary

            if not self._try_acquire_lock():
                logger.info("Purge lock unavailable; skipping this run")
                summary["ended_at"] = datetime.utcnow().isoformat()
                return summary
            summary["lock_acquired"] = True

            timezone_obj = resolve_purge_timezone(self.config.timezone_name)
            now_local = datetime.now(timezone_obj)
            project_cutoff_utc = compute_project_cutoff_utc_naive(
                now_local, self.config.project_init_ttl_days
            )

            project_candidates = self.project_repo.get_active_projects_older_than(
                cutoff_utc=project_cutoff_utc,
                limit=self.config.batch_size,
            )
            summary["project_candidate_count"] = len(project_candidates)

            for project in project_candidates:
                if self.config.dry_run:
                    logger.info(
                        "Dry-run project purge candidate: project_id=%s collection=%s",
                        project.project_id,
                        project.milvus_collection_name,
                    )
                    summary["skipped_count"] += 1
                    continue

                dropped = self.milvus.drop_collection(project.milvus_collection_name)
                if not dropped:
                    logger.error(
                        "Failed dropping Milvus collection for project_id=%s collection=%s",
                        project.project_id,
                        project.milvus_collection_name,
                    )
                    summary["error_count"] += 1
                    continue

                marked = self.project_repo.mark_project_purged(project.project_id)
                if not marked:
                    logger.error(
                        "Failed marking project_status as PURGED in DB for project_id=%s",
                        project.project_id,
                    )
                    summary["error_count"] += 1
                    continue

                summary["project_purged_count"] += 1

            rag_result = self._run_rag_purge(now_local=now_local)
            summary["rag_candidate_count"] = rag_result.get("candidate_count", 0)
            summary["rag_latest_candidate_count"] = rag_result.get(
                "latest_candidate_count", 0
            )
            summary["rag_non_latest_candidate_count"] = rag_result.get(
                "non_latest_candidate_count", 0
            )
            summary["rag_purged_count"] = rag_result.get("purged_count", 0)
            summary["rag_latest_purged_count"] = rag_result.get(
                "latest_purged_count", 0
            )
            summary["rag_non_latest_purged_count"] = rag_result.get(
                "non_latest_purged_count", 0
            )
            summary["skipped_count"] += rag_result.get("skipped_count", 0)
            summary["error_count"] += rag_result.get("error_count", 0)

            summary["total_candidate_count"] = (
                summary["project_candidate_count"] + summary["rag_candidate_count"]
            )
            summary["total_purged_count"] = (
                summary["project_purged_count"] + summary["rag_purged_count"]
            )

            logger.info(
                "Purge candidate summary: project_candidate_count=%s rag_latest_candidate_count=%s rag_non_latest_candidate_count=%s rag_candidate_count=%s total_candidate_count=%s",
                summary["project_candidate_count"],
                summary["rag_latest_candidate_count"],
                summary["rag_non_latest_candidate_count"],
                summary["rag_candidate_count"],
                summary["total_candidate_count"],
            )

            return summary
        finally:
            self._release_lock()
            summary["ended_at"] = datetime.utcnow().isoformat()
            self.close()

    # Backward-compatible entrypoint name used by initial runner wiring.
    def run_project_init_purge_once(self) -> dict:
        return self.run_purge_once()

    def _run_rag_purge(self, now_local: datetime) -> dict:
        result = {
            "candidate_count": 0,
            "latest_candidate_count": 0,
            "non_latest_candidate_count": 0,
            "purged_count": 0,
            "latest_purged_count": 0,
            "non_latest_purged_count": 0,
            "skipped_count": 0,
            "error_count": 0,
        }
        collection_cache: dict[tuple[str, str, str, str], str] = {}

        vector_store_type = os.getenv("VECTOR_STORE_TYPE", "milvus").lower()
        if vector_store_type != "milvus":
            logger.info(
                "Skipping RAG purge because VECTOR_STORE_TYPE=%s (RAG purge is Milvus scoped)",
                vector_store_type,
            )
            return result

        if not self.config.runtime_schema_sync:
            logger.info(
                "Runtime schema sync disabled via PURGE_RUNTIME_SCHEMA_SYNC=false; skipping ALTER/CREATE INDEX during purge"
            )

        for table_name in self._list_ingestion_tables():
            if self.config.runtime_schema_sync:
                self._ensure_rag_lifecycle_columns(table_name)
            tenant_id, classification_context, language = self._split_ingestion_table_name(table_name)
            if not tenant_id:
                continue

            if not self._is_tenant_purge_enabled(tenant_id, classification_context):
                logger.info(
                    "Skipping RAG purge for tenant=%s context=%s due to purge_enabled=false",
                    tenant_id,
                    classification_context,
                )
                continue

            ttl_project, ttl_latest, ttl_non_latest = self._resolve_ttls_for_tenant(
                tenant_id=tenant_id,
                classification_context=classification_context,
            )
            _ = ttl_project  # project ttl is used in project flow; kept for policy precedence symmetry

            latest_cutoff = compute_project_cutoff_utc_naive(now_local, ttl_latest)
            non_latest_cutoff = compute_project_cutoff_utc_naive(now_local, ttl_non_latest)

            try:
                latest_candidates = self._fetch_rag_candidates(table_name, True, latest_cutoff)
                non_latest_candidates = self._fetch_rag_candidates(table_name, False, non_latest_cutoff)
            except Exception:
                logger.exception(
                    "Error fetching RAG purge candidates for table=%s; skipping table",
                    table_name,
                )
                result["error_count"] += 1
                continue

            result["latest_candidate_count"] += len(latest_candidates)
            result["non_latest_candidate_count"] += len(non_latest_candidates)
            candidates = latest_candidates + non_latest_candidates
            result["candidate_count"] += len(candidates)

            logger.info(
                "RAG candidate buckets: table=%s rag_latest_candidate_count=%s rag_non_latest_candidate_count=%s rag_candidate_count=%s rag_latest_ttl_days=%s rag_non_latest_ttl_days=%s",
                table_name,
                len(latest_candidates),
                len(non_latest_candidates),
                len(candidates),
                ttl_latest,
                ttl_non_latest,
            )

            for row in candidates:
                collection_name = self._resolve_collection_for_rag_purge(
                    tenant_id=tenant_id,
                    classification_context=classification_context,
                    language=language,
                    source_id=row.get("source_id"),
                    cache=collection_cache,
                )

                if self.config.dry_run:
                    logger.info(
                        "Dry-run RAG purge candidate: table=%s source_id=%s is_latest=%s ingestion_id=%s version=%s collection=%s",
                        table_name,
                        row.get("source_id"),
                        row.get("is_latest"),
                        row["ingestion_id"],
                        row["version"],
                        collection_name,
                    )
                    result["skipped_count"] += 1
                    continue

                logger.info(
                    "RAG purge delete attempt: table=%s source_id=%s is_latest=%s ingestion_id=%s version=%s collection=%s",
                    table_name,
                    row.get("source_id"),
                    row.get("is_latest"),
                    row["ingestion_id"],
                    row["version"],
                    collection_name,
                )

                deleted = self.milvus.delete_by_ingestion_and_version(
                    collection_name=collection_name,
                    ingestion_id=row["ingestion_id"],
                    version=row["version"],
                )
                if not deleted:
                    logger.warning(
                        "RAG purge delete failed: table=%s source_id=%s is_latest=%s ingestion_id=%s version=%s collection=%s",
                        table_name,
                        row.get("source_id"),
                        row.get("is_latest"),
                        row["ingestion_id"],
                        row["version"],
                        collection_name,
                    )
                    result["error_count"] += 1
                    continue

                marked = self._mark_rag_row_purged(table_name, row["id"])
                if not marked:
                    logger.warning(
                        "RAG purge DB mark failed after Milvus delete: table=%s row_id=%s source_id=%s is_latest=%s ingestion_id=%s version=%s collection=%s",
                        table_name,
                        row.get("id"),
                        row.get("source_id"),
                        row.get("is_latest"),
                        row["ingestion_id"],
                        row["version"],
                        collection_name,
                    )
                    result["error_count"] += 1
                    continue

                logger.info(
                    "RAG purge delete success: table=%s row_id=%s source_id=%s is_latest=%s ingestion_id=%s version=%s collection=%s",
                    table_name,
                    row.get("id"),
                    row.get("source_id"),
                    row.get("is_latest"),
                    row["ingestion_id"],
                    row["version"],
                    collection_name,
                )

                result["purged_count"] += 1
                if row.get("is_latest") is True:
                    result["latest_purged_count"] += 1
                else:
                    result["non_latest_purged_count"] += 1

        return result

    def _resolve_collection_for_rag_purge(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        source_id: str | None,
        cache: dict[tuple[str, str, str, str], str],
    ) -> str:
        cache_key = (tenant_id, classification_context, language, source_id or "")
        cached = cache.get(cache_key)
        if cached:
            return cached

        if not source_id:
            collection_name = resolve_collection_name(
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                source_id=None,
            )
            cache[cache_key] = collection_name
            return collection_name

        project = self.project_repo.get_project_by_id(source_id)
        project_status = getattr(project, "project_status", None) if project else None
        project_collection = getattr(project, "milvus_collection_name", None) if project else None

        if project and project_status == "ACTIVE" and project_collection:
            collection_name = project_collection
            logger.info(
                "RAG purge collection resolution: source_id=%s project_status=%s collection=%s",
                source_id,
                project_status,
                collection_name,
            )
        else:
            collection_name = resolve_collection_name(
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                source_id=None,
            )
            logger.info(
                "RAG purge collection fallback: source_id=%s project_status=%s fallback_collection=%s",
                source_id,
                project_status,
                collection_name,
            )

        cache[cache_key] = collection_name
        return collection_name

    def _list_ingestion_tables(self) -> list[str]:
        query = text(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = :table_schema
              AND table_name LIKE '%\\_Ingestions' ESCAPE '\\'
            """
        )
        rows = self.db.execute(query, {"table_schema": APP_DB_SCHEMA}).fetchall()
        return [r.table_name for r in rows]

    def _split_ingestion_table_name(self, table_name: str) -> tuple[str | None, str | None, str | None]:
        if not table_name.endswith("_Ingestions"):
            return None, None, None
        parts = table_name[:-11].split("_")
        if len(parts) < 3:
            return None, None, None
        language = parts[-1]
        classification_context = parts[-2]
        tenant_id = "_".join(parts[:-2])
        return tenant_id, classification_context, language

    def _ensure_rag_lifecycle_columns(self, table_name: str) -> None:
        try:
            safe_table_name = (
                table_name.replace("-", "_").replace(".", "_").replace('"', "").lower()
            )
            self.db.execute(
                text(
                    f"""
                    ALTER TABLE "{table_name}"
                    ADD COLUMN IF NOT EXISTS last_accessed_at TIMESTAMP,
                    ADD COLUMN IF NOT EXISTS is_purged BOOLEAN NOT NULL DEFAULT FALSE,
                    ADD COLUMN IF NOT EXISTS purged_at TIMESTAMP;
                    """
                )
            )
            self.db.execute(
                text(
                    f"""
                    CREATE INDEX IF NOT EXISTS "idx_{safe_table_name}_purge_eligibility"
                    ON "{table_name}" (is_latest, is_purged, last_accessed_at);
                    """
                )
            )
            self.db.execute(
                text(
                    f"""
                    CREATE INDEX IF NOT EXISTS "idx_{safe_table_name}_purge_age"
                    ON "{table_name}" (
                        is_latest,
                        is_purged,
                        GREATEST(
                            COALESCE(last_accessed_at, TIMESTAMP 'epoch'),
                            COALESCE(updated_timestamp, TIMESTAMP 'epoch'),
                            COALESCE(created_timestamp, TIMESTAMP 'epoch')
                        )
                    );
                    """
                )
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            logger.warning("Failed ensuring lifecycle columns for table=%s", table_name, exc_info=True)

    def _fetch_rag_candidates(self, table_name: str, is_latest: bool, cutoff_utc: datetime) -> list[dict]:
        query = text(
            f"""
                        SELECT id, ingestion_id, version, source_id, is_latest
            FROM "{table_name}"
            WHERE is_latest = :is_latest
              AND COALESCE(is_purged, FALSE) = FALSE
                            AND purged_at IS NULL
                            AND GREATEST(
                                        COALESCE(last_accessed_at, TIMESTAMP 'epoch'),
                                        COALESCE(updated_timestamp, TIMESTAMP 'epoch'),
                                        COALESCE(created_timestamp, TIMESTAMP 'epoch')
                                    ) <= :cutoff_utc
                        ORDER BY GREATEST(
                                                COALESCE(last_accessed_at, TIMESTAMP 'epoch'),
                                                COALESCE(updated_timestamp, TIMESTAMP 'epoch'),
                                                COALESCE(created_timestamp, TIMESTAMP 'epoch')
                                         ) ASC
            LIMIT :batch_size
            """
        )
        rows = self.db.execute(
            query,
            {
                "is_latest": is_latest,
                "cutoff_utc": cutoff_utc,
                "batch_size": self.config.batch_size,
            },
        ).fetchall()
        return [dict(r._mapping) for r in rows]

    def _mark_rag_row_purged(self, table_name: str, row_id: int) -> bool:
        try:
            now = datetime.utcnow()
            self.db.execute(
                text(
                    f"""
                    UPDATE "{table_name}"
                    SET is_purged = TRUE,
                        purged_at = :purged_at,
                        updated_timestamp = :updated_timestamp
                    WHERE id = :row_id
                    """
                ),
                {
                    "purged_at": now,
                    "updated_timestamp": now,
                    "row_id": row_id,
                },
            )
            self.db.commit()
            return True
        except Exception:
            self.db.rollback()
            logger.warning("Failed marking RAG row purged table=%s row_id=%s", table_name, row_id, exc_info=True)
            return False

    def _resolve_ttls_for_tenant(self, tenant_id: str, classification_context: str) -> tuple[float, float, float]:
        project_ttl = self.config.project_init_ttl_days
        latest_ttl = self.config.rag_latest_ttl_days
        non_latest_ttl = self.config.rag_non_latest_ttl_days

        try:
            row = self.db.execute(
                text(
                    """
                    SELECT project_init_ttl_days, rag_latest_ttl_days, rag_non_latest_ttl_days
                    FROM em_tenant_configs
                    WHERE tenant_id = :tenant_id
                      AND LOWER(classification_context) = LOWER(:classification_context)
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "classification_context": classification_context,
                },
            ).fetchone()
            if row:
                project_ttl = float(row[0] or project_ttl)
                latest_ttl = float(row[1] or latest_ttl)
                non_latest_ttl = float(row[2] or non_latest_ttl)
        except Exception:
            self.db.rollback()
            logger.debug(
                "Tenant TTL columns unavailable for tenant=%s context=%s; using env defaults",
                tenant_id,
                classification_context,
                exc_info=True,
            )

        return project_ttl, latest_ttl, non_latest_ttl

    def _is_tenant_purge_enabled(self, tenant_id: str, classification_context: str) -> bool:
        try:
            row = self.db.execute(
                text(
                    """
                    SELECT purge_enabled
                    FROM em_tenant_configs
                    WHERE tenant_id = :tenant_id
                      AND LOWER(classification_context) = LOWER(:classification_context)
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "classification_context": classification_context,
                },
            ).fetchone()
            if row is None:
                return True
            value = row[0]
            return True if value is None else bool(value)
        except Exception:
            self.db.rollback()
            return True

    def _try_acquire_lock(self) -> bool:
        try:
            # Stable lock key for purge runner.
            row = self.db.execute(text("SELECT pg_try_advisory_lock(7142601)"))
            return bool(row.scalar())
        except Exception:
            self.db.rollback()
            logger.warning("Failed to acquire advisory lock", exc_info=True)
            return False

    def _release_lock(self) -> None:
        try:
            self.db.execute(text("SELECT pg_advisory_unlock(7142601)"))
            self.db.commit()
        except Exception:
            self.db.rollback()

    def close(self) -> None:
        try:
            self.project_repo.close()
        except Exception:
            logger.debug("Error closing purge service resources", exc_info=True)
        try:
            self.db.close()
        except Exception:
            logger.debug("Error closing purge DB session", exc_info=True)
