"""
MinIO File Storage Adapter - Cloud-native document storage
Modular design for managing document uploads and retrieval from MinIO

Key Features:
- Document upload/download from MinIO
- Pre-signed URL generation for secure, time-limited access to raw documents
- URL validation and expiry checking for consumer-side verification
"""

import logging
from typing import Optional, BinaryIO, List, Dict, Any
from minio import Minio
from minio.error import S3Error
import os
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass
import mimetypes

logger = logging.getLogger(__name__)


@dataclass
class PresignedUrlInfo:
    """
    Information about a generated pre-signed URL.
    
    **Business Justification**: 
    This dataclass provides structured information about pre-signed URLs,
    enabling downstream systems to:
    - Access the raw document via the secure URL
    - Know when the URL expires to handle refresh logic
    - Retrieve file metadata for processing decisions
    
    **Security Justification**:
    - Time-limited access prevents permanent exposure of documents
    - URL includes cryptographic signature verified by MinIO/S3
    """
    url: str  # The pre-signed GET URL
    expires_at: datetime  # UTC timestamp when URL expires
    expires_in_seconds: int  # Seconds until expiration (useful for consumers)
    bucket: str  # MinIO bucket name
    object_name: str  # Full object path in bucket
    file_size: Optional[int] = None  # File size in bytes (if available)
    content_type: Optional[str] = None  # MIME type (if available)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization"""
        return {
            "presigned_url": self.url,
            "url_expires_at": self.expires_at.isoformat(),
            "url_expires_in_seconds": self.expires_in_seconds,
            "bucket": self.bucket,
            "object_name": self.object_name,
            "file_size": self.file_size,
            "content_type": self.content_type
        }


class MinIOAdapter:
    """Singleton MinIO adapter for document storage"""
    
    _instance: Optional['MinIOAdapter'] = None
    _client: Optional[Minio] = None
    _presign_client: Optional[Minio] = None
    _endpoint: Optional[str] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(MinIOAdapter, cls).__new__(cls)
        return cls._instance
    
    def __init__(self):
        """Initialize MinIO client"""
        if self._client is None:
            try:
                self._endpoint = os.getenv('MINIO_ENDPOINT')
                access_key = os.getenv('MINIO_ACCESS_KEY')
                secret_key = os.getenv('MINIO_SECRET_KEY')
                use_ssl = os.getenv('MINIO_USE_SSL', 'false').lower() == 'true'
                
                logger.info(f"MinIO endpoint: {self._endpoint}, SSL: {use_ssl}")
                
                self._client = Minio(
                    self._endpoint,
                    access_key=access_key,
                    secret_key=secret_key,
                    secure=use_ssl
                )
                
                # Test connection
                self._client.list_buckets()
                logger.info(f"MinIO connection established: {self._endpoint}")
                
                # Ensure required buckets exist
                self._ensure_buckets_exist()

                # Create a separate client for presigned URL generation using the
                # external endpoint. The region is set explicitly to avoid a
                # network call for region discovery (the external endpoint is
                # not reachable from inside the cluster).
                external_endpoint = os.getenv('MINIO_EXTERNAL_ENDPOINT')
                if external_endpoint:
                    external_ssl = os.getenv('MINIO_EXTERNAL_USE_SSL', 'true').lower() == 'true'
                    self._presign_client = Minio(
                        external_endpoint,
                        access_key=access_key,
                        secret_key=secret_key,
                        secure=external_ssl,
                        region=os.getenv('MINIO_REGION')
                    )
                    logger.info(f"MinIO presign client configured with external endpoint")
                else:
                    self._presign_client = self._client
                    logger.info("No MINIO_EXTERNAL_ENDPOINT set, presigned URLs will use internal endpoint")

            except Exception as e:
                logger.error(f"Failed to connect to MinIO: {e}")
                raise
    
    def _ensure_buckets_exist(self):
        """Create required buckets if they don't exist"""
        buckets = [
            os.getenv('MINIO_BUCKET_DOCUMENTS'),
            os.getenv('MINIO_BUCKET_EMBEDDINGS')
        ]
        
        for bucket in buckets:
            try:
                if not self._client.bucket_exists(bucket):
                    self._client.make_bucket(bucket)
                    logger.info(f"Created MinIO bucket: {bucket}")
                else:
                    logger.debug(f"Bucket exists: {bucket}")
            except S3Error as e:
                logger.error(f"Error creating/checking bucket {bucket}: {e}")
    
    def upload_document(
        self,
        bucket: str,
        object_name: str,
        file_data: BinaryIO,
        file_size: int,
        content_type: Optional[str] = None,
        part_size: Optional[int] = None,
    ) -> bool:
        """
        Upload document to MinIO
        
        Args:
            bucket: MinIO bucket name
            object_name: Object path (e.g., tenant_id/ingestion_id/filename)
            file_data: File data stream
            file_size: File size in bytes
            content_type: MIME type
            part_size: Multipart part size in bytes for large files
            
        Returns:
            Success status
        """
        try:
            if content_type is None:
                content_type, _ = mimetypes.guess_type(object_name)
                content_type = content_type or 'application/octet-stream'
            
            put_kwargs = {
                "content_type": content_type,
            }
            if part_size:
                put_kwargs["part_size"] = part_size

            self._client.put_object(
                bucket,
                object_name,
                file_data,
                file_size,
                **put_kwargs,
            )
            
            logger.info(
                f"Document uploaded: {bucket}/{object_name} ({file_size} bytes), "
                f"multipart={'enabled' if part_size else 'disabled'}, part_size={part_size}"
            )
            return True
            
        except S3Error as e:
            logger.error(f"Failed to upload document: {e}")
            return False
    
    def download_document(
        self,
        bucket: str,
        object_name: str
    ) -> Optional[BinaryIO]:
        """
        Download document from MinIO
        
        Args:
            bucket: MinIO bucket name
            object_name: Object path
            
        Returns:
            File stream or None if failed
        """
        try:
            response = self._client.get_object(bucket, object_name)
            logger.info(f"Document downloaded: {bucket}/{object_name}")
            return response
        except S3Error as e:
            logger.error(f"Failed to download document: {e}")
            return None
    
    def delete_document(
        self,
        bucket: str,
        object_name: str
    ) -> bool:
        """
        Delete document from MinIO
        
        Args:
            bucket: MinIO bucket name
            object_name: Object path
            
        Returns:
            Success status
        """
        try:
            self._client.remove_object(bucket, object_name)
            logger.info(f"Document deleted: {bucket}/{object_name}")
            return True
        except S3Error as e:
            logger.error(f"Failed to delete document: {e}")
            return False
    
    def list_documents(
        self,
        bucket: str,
        prefix: str = ""
    ) -> List[str]:
        """
        List documents in bucket with optional prefix
        
        Args:
            bucket: MinIO bucket name
            prefix: Object prefix (e.g., tenant_id/)
            
        Returns:
            List of object names
        """
        try:
            objects = self._client.list_objects(bucket, prefix=prefix, recursive=True)
            object_names = [obj.object_name for obj in objects]
            logger.debug(f"Listed {len(object_names)} objects in {bucket}/{prefix}")
            return object_names
        except S3Error as e:
            logger.error(f"Failed to list documents: {e}")
            return []
    
    def generate_presigned_url_with_metadata(
        self,
        bucket: str,
        object_name: str,
        expires_in_minutes: int = 1440
    ) -> Optional[PresignedUrlInfo]:
        """
        Generate a pre-signed GET URL with full metadata for secure document access.
        
        **Business Justification**:
        Downstream systems require:
        1. A secure, time-limited URL to access raw document content
        2. Expiration information for proactive URL refresh
        3. File metadata for processing decisions
        
        **Technical Implementation**:
        - Uses MinIO's secure pre-signed URL mechanism
        - Default 1440-minute (24-hour) expiration balances security with usability
        - Includes file metadata from object stats when available
        
        **Works in Both Environments**:
        - Local: MinIO endpoint (localhost or docker)
        - Production: MinIO or S3-compatible storage with proper SSL
        
        Args:
            bucket: MinIO bucket name (e.g., 'enterprise-memory-documents')
            object_name: Full object path (e.g., 'tenant_id/context/lang/ingestion_id/filename.pdf')
            expires_in_minutes: URL expiration time in minutes (default: 1440 = 24 hours)
                               Common values: 30 (30 min), 60 (1 hour), 240 (4 hours), 1440 (24 hours), 10080 (7 days)
            
        Returns:
            PresignedUrlInfo with URL, expiration, and metadata - or None if failed
        """
        try:
            # Get object statistics for metadata
            file_size = None
            content_type = None
            try:
                stat = self._client.stat_object(bucket, object_name)
                file_size = stat.size
                content_type = stat.content_type
            except S3Error:
                logger.warning(f"Could not retrieve object stats for {bucket}/{object_name}")
            
            # Generate pre-signed URL using the presign client (external endpoint)
            url = self._presign_client.get_presigned_url(
                "GET",
                bucket,
                object_name,
                expires=timedelta(minutes=expires_in_minutes)
            )
            
            # Calculate expiration timestamp
            expires_at = datetime.now(timezone.utc) + timedelta(minutes=expires_in_minutes)
            expires_in_seconds = int(expires_in_minutes * 60)
            
            presigned_info = PresignedUrlInfo(
                url=url,
                expires_at=expires_at,
                expires_in_seconds=expires_in_seconds,
                bucket=bucket,
                object_name=object_name,
                file_size=file_size,
                content_type=content_type
            )
            
            logger.info(
                f"Generated pre-signed URL for {bucket}/{object_name} "
                f"(expires in {expires_in_minutes} minutes at {expires_at.isoformat()})"
            )
            
            return presigned_info
            
        except S3Error as e:
            logger.error(f"Failed to generate pre-signed URL: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error generating pre-signed URL: {e}")
            return None
    
    def get_object_stat(
        self,
        bucket: str,
        object_name: str
    ) -> Optional[dict]:
        """
        Get object metadata
        
        Args:
            bucket: MinIO bucket name
            object_name: Object path
            
        Returns:
            Object stat dict or None if failed
        """
        try:
            stat = self._client.stat_object(bucket, object_name)
            return {
                'size': stat.size,
                'etag': stat.etag,
                'last_modified': stat.last_modified,
                'content_type': stat.content_type
            }
        except S3Error as e:
            logger.error(f"Failed to get object stat: {e}")
            return None


def get_minio_adapter() -> MinIOAdapter:
    """Factory function to get MinIO adapter singleton"""
    return MinIOAdapter()
