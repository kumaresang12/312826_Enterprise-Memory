"""
AWS Managed PostgreSQL (RDS) Vector Store Adapter
Implements vector storage using AWS RDS PostgreSQL with psycopg2 and pgvector
Based on ReferenceETL RDS Handler pattern
"""

from typing import List, Dict, Any, Optional
import logging
import json
import os
from datetime import datetime
from dotenv import load_dotenv
import psycopg2
from psycopg2 import sql
from pgvector.psycopg2 import register_vector

from src.reinvention_ai_enterprise_memory.core.vectorstores.base_vector_store import VectorStoreAdapter

# Load environment variables
load_dotenv()

logger = logging.getLogger(__name__)

SQL_AND = " AND "


class AWSManagedPostgresVectorAdapter(VectorStoreAdapter):
    """
    AWS RDS PostgreSQL vector store adapter with dynamic table support
    Uses psycopg2 for direct database connection (no SQLAlchemy)
    Simplified: Chunks are always inserted (never updated), ingestions only update is_latest flag
    """
    
    def __init__(self):
        """Initialize RDS connection using environment variables"""
        try:
            db_schema = (os.getenv("DB_SCHEMA") or "enterprisememory").strip()
            # RDS connection configuration from environment
            rds_config = {
                "host": os.getenv("RDS_HOST"),
                "port": int(os.getenv("RDS_PORT")),
                "user": os.getenv("RDS_USER"),
                "password": os.getenv("RDS_PASSWORD"),
                "database": os.getenv("RDS_DATABASE")
            }
            
            # Validate required environment variables
            if not all([rds_config["host"], rds_config["user"], rds_config["password"]]):
                raise ValueError("Missing required RDS environment variables: RDS_HOST, RDS_USER, RDS_PASSWORD")
            
            # Create connection to RDS instance
            self.connection = psycopg2.connect(
                host=rds_config["host"],
                port=rds_config["port"],
                user=rds_config["user"],
                password=rds_config["password"],
                database=rds_config["database"],
                options=f"-csearch_path={db_schema}",
            )
            
            # Register pgvector extension
            register_vector(self.connection)
            
            # Create cursor for executing queries
            self.cursor = self.connection.cursor()
            
            logger.info(f"RDS connection established to {rds_config['host']}:{rds_config['port']}")
            
        except Exception as e:
            logger.error(f"Error connecting to RDS: {str(e)}", exc_info=True)
            raise
    
    def __del__(self):
        """Destructor to close connection when object is deleted"""
        self.close()
    
    # ========================================================================
    # HELPER METHODS - Dynamic Table Naming
    # ========================================================================
    
    def get_table_name(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        table_type: str
    ) -> str:
        """
        Construct dynamic table name
        Format: {tenant_id}_{classification_context}_{language}_Ingestions
        Example: EMtenant1_SOP_EN_Ingestions
        """
        if table_type == "ingestions":
            return f"{tenant_id}_{classification_context}_{language}_Ingestions"
        elif table_type == "chunks":
            return f"{tenant_id}_{classification_context}_{language}_Ingestions_Chunks"
        else:
            raise ValueError(f"Invalid table_type: {table_type}")
    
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
            
            query = sql.SQL("SELECT EXISTS(SELECT 1 FROM {} WHERE ingestion_id = %s)").format(
                sql.Identifier(table_name)
            )
            
            self.cursor.execute(query, (ingestion_id,))
            result = self.cursor.fetchone()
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
            
            query = sql.SQL(
                "SELECT version FROM {} WHERE ingestion_id = %s AND is_latest = TRUE"
            ).format(sql.Identifier(table_name))
            
            self.cursor.execute(query, (ingestion_id,))
            result = self.cursor.fetchone()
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
            
            # Tables are manually created in RDS (POC mode)
            
            fields = ", ".join(record.keys())
            placeholders = ", ".join(["%s"] * len(record))
            values = tuple(record.values())
            
            query = sql.SQL(f"INSERT INTO {{}} ({fields}) VALUES ({placeholders})").format(
                sql.Identifier(table_name)
            )
            
            self.cursor.execute(query, values)
            self.connection.commit()
            
            logger.info(f"Inserted ingestion record into {table_name}")
            return True
            
        except Exception as e:
            logger.error(f"Error inserting ingestion: {str(e)}", exc_info=True)
            self.connection.rollback()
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
            
            query = sql.SQL(
                "UPDATE {} SET is_latest = %s, updated_timestamp = %s WHERE ingestion_id = %s AND version = %s"
            ).format(sql.Identifier(table_name))
            
            self.cursor.execute(query, (is_latest, datetime.utcnow(), ingestion_id, version))
            self.connection.commit()
            
            logger.info(f"Updated is_latest={is_latest} for ingestion {ingestion_id} v{version}")
            return True
            
        except Exception as e:
            logger.error(f"Error updating is_latest: {str(e)}", exc_info=True)
            self.connection.rollback()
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
                conditions = SQL_AND.join([f"{key} = %s" for key in condition.keys()])
                values = tuple(condition.values())
                query_str = f"SELECT {columns_str} FROM {{}} WHERE {conditions}"
            else:
                query_str = f"SELECT {columns_str} FROM {{}}"
                values = tuple()
            
            if max_rows:
                query_str += f" LIMIT {max_rows}"
            
            query = sql.SQL(query_str).format(sql.Identifier(table_name))
            self.cursor.execute(query, values)
            results = self.cursor.fetchall()
            
            # Convert to list of dictionaries
            return [dict(zip(columns, row)) for row in results]
            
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
            placeholders = ", ".join(["%s"] * len(record))
            values = tuple(record.values())
            
            query = sql.SQL(f"INSERT INTO {{}} ({fields}) VALUES ({placeholders})").format(
                sql.Identifier(table_name)
            )
            
            self.cursor.execute(query, values)
            self.connection.commit()
            
            return True
            
        except Exception as e:
            logger.error(f"Error inserting chunk: {str(e)}", exc_info=True)
            self.connection.rollback()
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
                conditions = SQL_AND.join([f"{key} = %s" for key in condition.keys()])
                values = tuple(condition.values())
                query_str = f"SELECT {columns_str} FROM {{}} WHERE {conditions}"
            else:
                query_str = f"SELECT {columns_str} FROM {{}}"
                values = tuple()
            
            if max_rows:
                query_str += f" LIMIT {max_rows}"
            
            query = sql.SQL(query_str).format(sql.Identifier(table_name))
            self.cursor.execute(query, values)
            results = self.cursor.fetchall()
            
            # Convert to list of dictionaries
            return [dict(zip(columns, row)) for row in results]
            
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
        Store embeddings in RDS PostgreSQL dynamic table (batch insert)
        Follows RDS Handler pattern: Insert all chunks, return True only if ALL succeed
        """
        try:
            table_name = self.get_table_name(tenant_id, classification_context, language, "chunks")
            
            # Tables are manually created in RDS (POC mode)
            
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
            
            query = sql.SQL(
                "UPDATE {} SET is_latest = FALSE, updated_timestamp = %s WHERE ingestion_id = %s AND version < %s"
            ).format(sql.Identifier(table_name))
            
            self.cursor.execute(query, (datetime.utcnow(), ingestion_id, current_version))
            self.connection.commit()
            
            rows_updated = self.cursor.rowcount
            logger.info(f"Marked {rows_updated} previous version(s) as not latest for ingestion {ingestion_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error marking previous versions: {str(e)}", exc_info=True)
            self.connection.rollback()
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
        Search for similar embeddings in RDS PostgreSQL dynamic table
        Note: Placeholder - use pgvector extension for production similarity search with vector operations
        """
        try:
            chunks = self.select_chunks(
                tenant_id=tenant_id,
                classification_context=classification_context,
                language=language,
                columns=["chunk_id", "chunk_text", "file_name", "topic_name", "page_number"],
                max_rows=top_k
            )
            
            return chunks
            
        except Exception as e:
            logger.error(f"Error searching similar: {str(e)}", exc_info=True)
            return []
    
    def search_similar_chunks(
        self,
        tenant_id: str,
        classification_context: str,
        language: str,
        query_embedding: List[float],
        limit: int = 10,
        threshold: float = 0.0,
        source_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Search for similar chunks using cosine similarity (pgvector)
        
        Args:
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            query_embedding: Query vector embedding
            limit: Maximum number of results to return
            threshold: Minimum cosine similarity threshold (0.0 to 1.0)
            source_id: Optional source_id filter - only return chunks from this source
            
        Returns:
            List of chunk records with cosine_similarity field
        """
        try:
            chunks_table = self.get_table_name(tenant_id, classification_context, language, "chunks")
            ingestions_table = self.get_table_name(tenant_id, classification_context, language, "ingestions")
            
            # Convert embedding to PostgreSQL vector format
            embedding_str = "[" + ",".join(map(str, query_embedding)) + "]"
            
            # Build WHERE clause with optional source_id filter
            # Deduplication removed - return all chunks regardless of is_latest status
            where_conditions = ["1 - (c.chunk_embedding::vector <=> %s::vector) >= %s"]
            query_params = [embedding_str, embedding_str, threshold]
            
            if source_id:
                where_conditions.append("i.source_id = %s")
                query_params.append(source_id)
            
            where_clause = " AND ".join(where_conditions)
            
            # Cosine similarity query using pgvector <=> operator with JOIN to get source_id
            # Cast TEXT column to vector type: chunk_embedding::vector
            # 1 - (embedding <=> query) gives cosine similarity (higher = more similar)
            query = f"""
                SELECT 
                    c.ingested_chunks_id,
                    c.chunk_id,
                    c.chunk_text,
                    c.file_name,
                    c.page_number,
                    c.topic_id,
                    c.topic_name,
                    c.version,
                    i.source_id,
                    1 - (c.chunk_embedding::vector <=> %s::vector) AS cosine_similarity 
                FROM {chunks_table} c
                LEFT JOIN {ingestions_table} i 
                    ON c.ingested_chunks_id = i.ingested_chunks_id
                WHERE {where_clause}
                ORDER BY cosine_similarity DESC 
                LIMIT %s
            """
            
            query_params.append(limit)
            
            self.cursor.execute(query, tuple(query_params))
            results = self.cursor.fetchall()
            
            # Convert to list of dictionaries
            columns = [
                "ingested_chunks_id",
                "chunk_id",
                "chunk_text",
                "file_name",
                "page_number",
                "topic_id",
                "topic_name",
                "version",
                "source_id",
                "cosine_similarity"
            ]
            chunks_data = [dict(zip(columns, row)) for row in results]
            
            logger.info(
                f"Found {len(chunks_data)} chunks with similarity >= {threshold} "
                f"in {chunks_table} (limit={limit})"
            )
            
            return chunks_data
            
        except Exception as e:
            logger.error(f"Error in search_similar_chunks: {str(e)}", exc_info=True)
            return []
    
    def mark_previous_chunks_old(
        self,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str
    ) -> bool:
        """
        Mark all chunks for an ingestion as not latest (for amendment flow)
        
        Args:
            ingestion_id: Ingestion identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            
        Returns:
            True if successful
        """
        try:
            chunks_table = self.get_table_name(tenant_id, classification_context, language, "chunks")
            
            # Mark all chunks as not latest
            update_query = f"""
                UPDATE {chunks_table}
                SET is_latest = FALSE
                WHERE ingested_chunks_id LIKE %s
            """
            self.cursor.execute(update_query, (f"{ingestion_id}%",))
            
            self.connection.commit()
            rows_updated = self.cursor.rowcount
            logger.info(
                f"Marked {rows_updated} chunks as not latest for ingestion {ingestion_id} in {chunks_table}"
            )
            return True
            
        except Exception as e:
            logger.error(f"Error marking chunks as old: {str(e)}", exc_info=True)
            try:
                self.connection.rollback()
            except Exception as rollback_error:
                logger.error(f"Failed to rollback transaction: {str(rollback_error)}", exc_info=True)
            return False
    
    def update_latest_version(
        self,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        target_version: int
    ) -> bool:
        """
        Update is_latest flag in chunks table for rollback
        
        Args:
            ingestion_id: Ingestion identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            target_version: Version to mark as latest
            
        Returns:
            True if successful
        """
        try:
            chunks_table = self.get_table_name(tenant_id, classification_context, language, "chunks")
            
            # Mark all versions of this ingestion as not latest
            update_all_query = f"""
                UPDATE {chunks_table}
                SET is_latest = FALSE
                WHERE ingested_chunks_id LIKE %s
            """
            self.cursor.execute(update_all_query, (f"{ingestion_id}%",))
            
            # Mark target version as latest
            update_target_query = f"""
                UPDATE {chunks_table}
                SET is_latest = TRUE
                WHERE version = %s 
                AND ingested_chunks_id LIKE %s
            """
            self.cursor.execute(update_target_query, (target_version, f"{ingestion_id}%"))
            
            self.connection.commit()
            logger.info(
                f"Updated chunks table {chunks_table}: marked version {target_version} as latest "
                f"for ingestion {ingestion_id}"
            )
            return True
            
        except Exception as e:
            logger.error(f"Error updating latest version in chunks: {str(e)}", exc_info=True)
            try:
                self.connection.rollback()
            except Exception as rollback_error:
                logger.error(f"Failed to rollback transaction: {str(rollback_error)}", exc_info=True)
            return False
    
    def close(self):
        """Close database connection"""
        try:
            if hasattr(self, 'cursor') and self.cursor:
                self.cursor.close()
            if hasattr(self, 'connection') and self.connection:
                self.connection.close()
                logger.info("RDS connection closed")
        except Exception as e:
            logger.error(f"Error closing connection: {str(e)}", exc_info=True)
