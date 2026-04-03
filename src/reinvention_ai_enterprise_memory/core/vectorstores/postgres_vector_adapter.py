"""
PostgreSQL Vector Store Adapter - Simplified Implementation
Implements vector storage using PostgreSQL with dynamic table naming
Based on RDS Handler pattern - Inserts only, with is_latest flag management
"""

from typing import List, Dict, Any, Optional
import logging
import json
from datetime import datetime
from sqlalchemy import text

from src.reinvention_ai_enterprise_memory.core.vectorstores.base_vector_store import VectorStoreAdapter

logger = logging.getLogger(__name__)


class PostgresVectorAdapter(VectorStoreAdapter):
    """
    PostgreSQL vector store adapter with dynamic table support
    Simplified: Chunks are always inserted (never updated), ingestions only update is_latest flag
    """
    
    def __init__(self):
        from config.database import SessionLocal, get_table_name
        self.db = SessionLocal()
        self.get_table_name = get_table_name
    
    # ========================================================================
    # INGESTION TABLE OPERATIONS
    # ========================================================================
    
    def check_ingestion_exists(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        ingestion_id: str
    ) -> bool:
        """Check if an ingestion record exists"""
        try:
            table_name = self.get_table_name(tenant_id, classification_context, language, "ingestions")
            
            query = text(f"""
                SELECT EXISTS(
                    SELECT 1 FROM {table_name} 
                    WHERE ingestion_id = :ingestion_id
                )
            """)
            
            result = self.db.execute(query, {"ingestion_id": ingestion_id}).fetchone()
            return result[0] if result else False
            
        except Exception as e:
            logger.error(f"Error checking ingestion exists: {str(e)}", exc_info=True)
            return False
    
    def get_latest_version(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        ingestion_id: str
    ) -> int:
        """Get the latest version number for an ingestion"""
        try:
            table_name = self.get_table_name(tenant_id, classification_context, language, "ingestions")
            
            query = text(f"""
                SELECT version FROM {table_name}
                WHERE ingestion_id = :ingestion_id AND is_latest = TRUE
            """)
            
            result = self.db.execute(query, {"ingestion_id": ingestion_id}).fetchone()
            return result[0] if result else 0
            
        except Exception as e:
            logger.error(f"Error getting latest version: {str(e)}", exc_info=True)
            return 0
    
    def insert_ingestion(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        record: Dict[str, Any]
    ) -> bool:
        """Insert an ingestion record (always insert, never update)"""
        try:
            table_name = self.get_table_name(tenant_id, classification_context, language, "ingestions")
            
            fields = ", ".join(record.keys())
            placeholders = ", ".join([f":{key}" for key in record.keys()])
            
            query = text(f"""
                INSERT INTO {table_name} ({fields})
                VALUES ({placeholders})
            """)
            
            self.db.execute(query, record)
            self.db.commit()
            
            logger.info(f"Inserted ingestion record into {table_name}")
            return True
            
        except Exception as e:
            logger.error(f"Error inserting ingestion: {str(e)}", exc_info=True)
            self.db.rollback()
            return False
    
    def update_ingestion_is_latest(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        ingestion_id: str,
        version: int,
        is_latest: bool
    ) -> bool:
        """Update ONLY is_latest flag for an ingestion (ONLY update operation allowed)"""
        try:
            table_name = self.get_table_name(tenant_id, classification_context, language, "ingestions")
            
            query = text(f"""
                UPDATE {table_name}
                SET is_latest = :is_latest, updated_timestamp = :updated_timestamp
                WHERE ingestion_id = :ingestion_id AND version = :version
            """)
            
            self.db.execute(query, {
                "is_latest": is_latest,
                "updated_timestamp": datetime.utcnow(),
                "ingestion_id": ingestion_id,
                "version": version
            })
            
            self.db.commit()
            
            logger.info(f"Updated is_latest={is_latest} for ingestion {ingestion_id} v{version}")
            return True
            
        except Exception as e:
            logger.error(f"Error updating is_latest: {str(e)}", exc_info=True)
            self.db.rollback()
            return False
    
    def select_ingestion(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        columns: List[str],
        condition: Optional[Dict[str, Any]] = None,
        max_rows: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Select ingestion records"""
        try:
            table_name = self.get_table_name(tenant_id, classification_context, language, "ingestions")
            
            columns_str = ", ".join(columns)
            
            if condition:
                where_clause = " AND ".join([f"{key} = :{key}" for key in condition.keys()])
                query_str = f"SELECT {columns_str} FROM {table_name} WHERE {where_clause}"
            else:
                query_str = f"SELECT {columns_str} FROM {table_name}"
                condition = {}
            
            if max_rows:
                query_str += f" LIMIT {max_rows}"
            
            query = text(query_str)
            results = self.db.execute(query, condition).fetchall()
            
            return [dict(row._mapping) for row in results]
            
        except Exception as e:
            logger.error(f"Error selecting ingestion: {str(e)}", exc_info=True)
            return []
    
    # ========================================================================
    # CHUNKS TABLE OPERATIONS (INSERT ONLY - NO UPDATES)
    # ========================================================================
    
    def insert_chunk(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        record: Dict[str, Any]
    ) -> bool:
        """Insert a chunk record (always insert, never update - chunks are unique)"""
        try:
            table_name = self.get_table_name(tenant_id, classification_context, language, "chunks")
            
            fields = ", ".join(record.keys())
            placeholders = ", ".join([f":{key}" for key in record.keys()])
            
            query = text(f"""
                INSERT INTO {table_name} ({fields})
                VALUES ({placeholders})
            """)
            
            self.db.execute(query, record)
            self.db.commit()
            
            return True
            
        except Exception as e:
            logger.error(f"Error inserting chunk: {str(e)}", exc_info=True)
            self.db.rollback()
            return False
    
    def select_chunks(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        columns: List[str],
        condition: Optional[Dict[str, Any]] = None,
        max_rows: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Select chunk records"""
        try:
            table_name = self.get_table_name(tenant_id, classification_context, language, "chunks")
            
            columns_str = ", ".join(columns)
            
            if condition:
                where_clause = " AND ".join([f"{key} = :{key}" for key in condition.keys()])
                query_str = f"SELECT {columns_str} FROM {table_name} WHERE {where_clause}"
            else:
                query_str = f"SELECT {columns_str} FROM {table_name}"
                condition = {}
            
            if max_rows:
                query_str += f" LIMIT {max_rows}"
            
            query = text(query_str)
            results = self.db.execute(query, condition).fetchall()
            
            return [dict(row._mapping) for row in results]
            
        except Exception as e:
            logger.error(f"Error selecting chunks: {str(e)}", exc_info=True)
            return []
    
    # ========================================================================
    # HIGH-LEVEL WORKFLOW OPERATIONS (Main Interface)
    # ========================================================================
    
    def store_embeddings(
        self,
        ingested_chunks_id: str,
        chunks: List[Dict[str, Any]],
        tenant_id: str,
        classification_context: str,
        language: str,
        file_name: str,
        version: int = 1,
        ingestion_id: Optional[str] = None,
        source_id: Optional[str] = None,
        **kwargs,
    ) -> bool:
        """
        Store embeddings in PostgreSQL dynamic table (batch insert)
        Follows RDS Handler pattern: Insert all chunks, return True only if ALL succeed
        """
        try:
            table_name = self.get_table_name(tenant_id, classification_context, language, "chunks")
            
            logger.info(f"Storing {len(chunks)} chunks with ingested_chunks_id={ingested_chunks_id} in {table_name}")
            
            success_count = 0
            for chunk in chunks:
                record = {
                    "ingested_chunks_id": ingested_chunks_id,
                    "chunk_id": chunk['chunk_id'],
                    "topic_id": chunk.get('topic_id'),
                    "topic_name": chunk.get('topic_name'),
                    "chunk_text": chunk['chunk_text'],
                    "chunk_embedding": json.dumps(chunk['chunk_embedding']),
                    "file_name": file_name,
                    "page_number": chunk.get('page_number'),
                    "version": version,
                    "is_latest": True,
                    "created_timestamp": datetime.utcnow(),
                    "updated_timestamp": datetime.utcnow()
                }
                
                if self.insert_chunk(tenant_id, classification_context, language, record):
                    success_count += 1
                else:
                    logger.error(f"Failed to insert chunk {chunk['chunk_id']}")
                    return False
            
            logger.info(f"Successfully stored {success_count}/{len(chunks)} chunks in {table_name}")
            return success_count == len(chunks)
            
        except Exception as e:
            logger.error(f"Error storing embeddings: {str(e)}", exc_info=True)
            return False
    
    def mark_previous_versions_not_latest(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        ingestion_id: str,
        current_version: int
    ) -> bool:
        """Mark previous versions as not latest (called AFTER new version chunks are inserted)"""
        try:
            table_name = self.get_table_name(tenant_id, classification_context, language, "ingestions")
            
            query = text(f"""
                UPDATE {table_name}
                SET is_latest = FALSE, updated_timestamp = :updated_timestamp
                WHERE ingestion_id = :ingestion_id 
                AND version < :current_version
            """)
            
            result = self.db.execute(query, {
                "updated_timestamp": datetime.utcnow(),
                "ingestion_id": ingestion_id,
                "current_version": current_version
            })
            
            self.db.commit()
            
            rows_updated = result.rowcount
            logger.info(f"Marked {rows_updated} previous version(s) as not latest for ingestion {ingestion_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error marking previous versions: {str(e)}", exc_info=True)
            self.db.rollback()
            return False
    
    def search_similar(
        self,
        query_embedding: List[float],
        tenant_id: str,
        classification_context: str,
        language: str,
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Search for similar embeddings in PostgreSQL dynamic table
        Note: Placeholder - use pgvector extension for production similarity search
        Deduplication removed - returns all chunks regardless of is_latest status
        """
        try:
            chunks = self.select_chunks(
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                columns=["chunk_id", "chunk_text", "file_name", "topic_name", "page_number"],
                condition={},  # No filter - return all chunks
                max_rows=top_k
            )
            
            return chunks
            
        except Exception as e:
            logger.error(f"Error searching similar: {str(e)}", exc_info=True)
            return []
    
    def close(self):
        """Close database connection"""
        self.db.close()
