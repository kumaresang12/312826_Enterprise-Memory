"""
PostgreSQL Raw Data Adapter - Long-term storage for raw text and metadata
Stores conversation history, raw document text, and metadata for future retrieval
"""

import logging
from typing import Optional, List, Dict, Any
import psycopg2
from psycopg2.extras import RealDictCursor, Json
from contextlib import contextmanager
import os

logger = logging.getLogger(__name__)


class PostgresRawAdapter:
    """Singleton adapter for PostgreSQL raw data storage"""
    
    _instance: Optional['PostgresRawAdapter'] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(PostgresRawAdapter, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        """Initialize PostgreSQL connection"""
        if not self._initialized:
            try:
                self.host = os.getenv('POSTGRES_HOST')
                self.port = int(os.getenv('POSTGRES_PORT'))
                self.user = os.getenv('POSTGRES_USER')
                self.password = os.getenv('POSTGRES_PASSWORD')
                self.database = os.getenv('POSTGRES_DB')
                self.db_schema = (os.getenv('DB_SCHEMA') or 'enterprisememory').strip()
                
                # Test connection
                self._test_connection()
                logger.info(f"PostgreSQL connection configured: {self.host}:{self.port}")
                self._initialized = True
                
            except Exception as e:
                logger.error(f"Failed to configure PostgreSQL: {e}")
                raise
    
    def _test_connection(self):
        """Test database connection"""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.close()
            conn.close()
            logger.debug("PostgreSQL connection test successful")
        except Exception as e:
            logger.error(f"PostgreSQL connection test failed: {e}")
            raise
    
    def _get_connection(self):
        """Get database connection"""
        return psycopg2.connect(
            host=self.host,
            port=self.port,
            user=self.user,
            password=self.password,
            database=self.database,
            options=f"-csearch_path={self.db_schema}",
        )
    
    @contextmanager
    def _get_cursor(self):
        """Context manager for database cursor"""
        conn = self._get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        try:
            yield cursor
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            cursor.close()
            conn.close()
    
    def create_raw_documents_table(self) -> bool:
        """Create raw documents table if not exists"""
        try:
            with self._get_cursor() as cursor:
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS raw_documents (
                        id SERIAL PRIMARY KEY,
                        ingestion_id VARCHAR(256) UNIQUE NOT NULL,
                        tenant_id VARCHAR(256) NOT NULL,
                        classification_context VARCHAR(256) NOT NULL,
                        language VARCHAR(10) NOT NULL,
                        filename VARCHAR(512) NOT NULL,
                        file_size INTEGER,
                        raw_text TEXT,
                        minio_path VARCHAR(512),
                        source_id VARCHAR(256),
                        metadata JSONB,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        INDEX raw_documents_tenant_idx (tenant_id),
                        INDEX raw_documents_ingestion_idx (ingestion_id),
                        INDEX raw_documents_context_idx (classification_context)
                    );
                """)
            logger.info("raw_documents table created/verified")
            return True
        except Exception as e:
            logger.error(f"Failed to create raw_documents table: {e}")
            return False
    
    def store_raw_document(
        self,
        ingestion_id: str,
        tenant_id: str,
        classification_context: str,
        language: str,
        filename: str,
        file_size: int,
        raw_text: str,
        minio_path: str,
        source_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Store raw document text and metadata
        
        Args:
            ingestion_id: Unique ingestion identifier
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            filename: Original filename
            file_size: File size in bytes
            raw_text: Full raw text content
            minio_path: Path in MinIO storage
            source_id: Source/use case identifier
            metadata: Additional metadata
            
        Returns:
            Success status
        """
        try:
            with self._get_cursor() as cursor:
                cursor.execute("""
                    INSERT INTO raw_documents (
                        ingestion_id, tenant_id, classification_context, language,
                        filename, file_size, raw_text, minio_path, source_id, metadata
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (ingestion_id) DO UPDATE SET
                        raw_text = EXCLUDED.raw_text,
                        metadata = EXCLUDED.metadata,
                        updated_at = CURRENT_TIMESTAMP
                """, (
                    ingestion_id, tenant_id, classification_context, language,
                    filename, file_size, raw_text, minio_path, source_id,
                    Json(metadata) if metadata else None
                ))
            logger.info(f"Stored raw document: {ingestion_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to store raw document: {e}")
            return False
    
    def get_raw_document(self, ingestion_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve raw document by ingestion ID"""
        try:
            with self._get_cursor() as cursor:
                cursor.execute(
                    "SELECT * FROM raw_documents WHERE ingestion_id = %s",
                    (ingestion_id,)
                )
                result = cursor.fetchone()
                return dict(result) if result else None
        except Exception as e:
            logger.error(f"Failed to retrieve raw document: {e}")
            return None
    
    def search_raw_documents(
        self,
        tenant_id: str,
        query: Optional[str] = None,
        classification_context: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Search raw documents with filters
        
        Args:
            tenant_id: Tenant identifier
            query: Text search query (searches in raw_text)
            classification_context: Filter by classification context
            limit: Maximum results
            
        Returns:
            List of matching documents
        """
        try:
            where_clauses = ["tenant_id = %s"]
            params = [tenant_id]
            
            if classification_context:
                where_clauses.append("classification_context = %s")
                params.append(classification_context)
            
            if query:
                where_clauses.append("raw_text ILIKE %s")
                params.append(f"%{query}%")
            
            where_sql = " AND ".join(where_clauses)
            
            with self._get_cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT * FROM raw_documents 
                    WHERE {where_sql}
                    ORDER BY created_at DESC
                    LIMIT %s
                    """,
                    params + [limit]
                )
                results = cursor.fetchall()
                return [dict(row) for row in results]
        except Exception as e:
            logger.error(f"Failed to search raw documents: {e}")
            return []
    
    def create_conversation_history_table(self) -> bool:
        """Create conversation history table for tracking retrieval interactions"""
        try:
            with self._get_cursor() as cursor:
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS conversation_history (
                        id SERIAL PRIMARY KEY,
                        conversation_id VARCHAR(256) NOT NULL,
                        tenant_id VARCHAR(256) NOT NULL,
                        user_query TEXT NOT NULL,
                        retrieved_documents JSONB,
                        response TEXT,
                        metadata JSONB,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        INDEX conversation_history_tenant_idx (tenant_id),
                        INDEX conversation_history_conversation_idx (conversation_id)
                    );
                """)
            logger.info("conversation_history table created/verified")
            return True
        except Exception as e:
            logger.error(f"Failed to create conversation_history table: {e}")
            return False
    
    def store_conversation(
        self,
        conversation_id: str,
        tenant_id: str,
        user_query: str,
        retrieved_documents: Optional[List[Dict[str, Any]]] = None,
        response: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Store conversation history"""
        try:
            with self._get_cursor() as cursor:
                cursor.execute("""
                    INSERT INTO conversation_history (
                        conversation_id, tenant_id, user_query, retrieved_documents, response, metadata
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                """, (
                    conversation_id, tenant_id, user_query,
                    Json(retrieved_documents) if retrieved_documents else None,
                    response,
                    Json(metadata) if metadata else None
                ))
            return True
        except Exception as e:
            logger.error(f"Failed to store conversation: {e}")
            return False
    
    def get_conversation_history(
        self,
        conversation_id: str,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get conversation history"""
        try:
            with self._get_cursor() as cursor:
                cursor.execute(
                    """
                    SELECT * FROM conversation_history 
                    WHERE conversation_id = %s
                    ORDER BY created_at DESC
                    LIMIT %s
                    """,
                    (conversation_id, limit)
                )
                results = cursor.fetchall()
                return [dict(row) for row in results]
        except Exception as e:
            logger.error(f"Failed to get conversation history: {e}")
            return []


def get_postgres_raw_adapter() -> PostgresRawAdapter:
    """Factory function to get PostgreSQL adapter singleton"""
    return PostgresRawAdapter()
