"""
Cohere Embeddings Module via AWS Bedrock

This module provides embedding generation using Cohere's embed-multilingual-v3
model accessed through AWS Bedrock.

Setup:
1. Configure AWS credentials via environment variables or AWS CLI:
   - AWS_ACCESS_KEY_ID
   - AWS_SECRET_ACCESS_KEY
   - AWS_DEFAULT_REGION (default: us-east-1)

2. Ensure you have access to Cohere models in AWS Bedrock
"""

import os
import json
from typing import List, Union, Optional
import numpy as np

try:
    import boto3
    from botocore.config import Config
except ImportError:
    raise ImportError(
        "boto3 is required for AWS Bedrock. Install with: pip install boto3"
    )


# Cohere model configuration
COHERE_MODEL_ID = "cohere.embed-multilingual-v3"
EMBEDDING_DIMENSION = 1024  # Cohere embed-multilingual-v3 dimension


class CohereEmbeddings:
    """
    Cohere Embeddings via AWS Bedrock.
    
    This class provides methods to generate embeddings using Cohere's
    embed-multilingual-v3 model through AWS Bedrock.
    """
    
    def __init__(
        self,
        aws_access_key_id: Optional[str] = None,
        aws_secret_access_key: Optional[str] = None,
        region_name: str = "us-east-1",
        model_id: str = COHERE_MODEL_ID
    ):
        """
        Initialize the Cohere embeddings client.
        
        Args:
            aws_access_key_id: AWS access key (uses env var if not provided)
            aws_secret_access_key: AWS secret key (uses env var if not provided)
            region_name: AWS region where Bedrock is available
            model_id: Cohere model ID in Bedrock
        """
        self.model_id = model_id
        self.region_name = region_name
        self.dimension = EMBEDDING_DIMENSION
        
        # Get credentials from env vars if not provided
        self.aws_access_key_id = aws_access_key_id or os.getenv("AWS_ACCESS_KEY_ID")
        self.aws_secret_access_key = aws_secret_access_key or os.getenv("AWS_SECRET_ACCESS_KEY")
        
        if not self.aws_access_key_id or not self.aws_secret_access_key:
            raise ValueError(
                "AWS credentials not found. Set AWS_ACCESS_KEY_ID and "
                "AWS_SECRET_ACCESS_KEY environment variables or pass them directly."
            )
        
        # Configure boto3 client with retry settings
        config = Config(
            region_name=region_name,
            retries={
                'max_attempts': 3,
                'mode': 'adaptive'
            }
        )
        
        self.client = boto3.client(
            'bedrock-runtime',
            aws_access_key_id=self.aws_access_key_id,
            aws_secret_access_key=self.aws_secret_access_key,
            region_name=region_name,
            config=config
        )
        
        print(f"[CohereEmbeddings] Initialized with model: {model_id}")
        print(f"[CohereEmbeddings] Region: {region_name}")
        print(f"[CohereEmbeddings] Embedding dimension: {self.dimension}")
    
    def encode(
        self,
        texts: Union[str, List[str]],
        input_type: str = "search_document",
        truncate: str = "END",
        normalize: bool = True,
        batch_size: int = 96
    ) -> np.ndarray:
        """
        Generate embeddings for input texts.
        
        Args:
            texts: Single text or list of texts to embed
            input_type: Type of input - 'search_document', 'search_query', 
                       'classification', or 'clustering'
            truncate: Truncation strategy - 'NONE', 'START', or 'END'
            normalize: Whether to normalize embeddings
            batch_size: Maximum texts per API call (Cohere limit is 96)
        
        Returns:
            numpy array of embeddings with shape (n_texts, dimension)
        """
        # Ensure texts is a list
        if isinstance(texts, str):
            texts = [texts]
        
        if not texts:
            return np.array([])
        
        all_embeddings = []
        
        # Process in batches
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            batch_embeddings = self._embed_batch(
                batch, 
                input_type=input_type,
                truncate=truncate
            )
            all_embeddings.extend(batch_embeddings)
            
            if len(texts) > batch_size:
                print(f"[CohereEmbeddings] Processed batch {i//batch_size + 1}/{(len(texts)-1)//batch_size + 1}")
        
        embeddings = np.array(all_embeddings)
        
        # Normalize if requested
        if normalize:
            norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
            embeddings = embeddings / np.maximum(norms, 1e-12)
        
        print(f"[CohereEmbeddings] Generated {len(embeddings)} embeddings")
        return embeddings
    
    def _embed_batch(
        self,
        texts: List[str],
        input_type: str = "search_document",
        truncate: str = "END"
    ) -> List[List[float]]:
        """
        Embed a batch of texts using AWS Bedrock.
        
        Args:
            texts: List of texts to embed
            input_type: Type of input for Cohere model
            truncate: Truncation strategy
        
        Returns:
            List of embeddings
        """
        # Prepare request body for Cohere
        request_body = {
            "texts": texts,
            "input_type": input_type,
            "truncate": truncate
        }
        
        try:
            # Call Bedrock
            response = self.client.invoke_model(
                modelId=self.model_id,
                contentType="application/json",
                accept="application/json",
                body=json.dumps(request_body)
            )
            
            # Parse response
            response_body = json.loads(response['body'].read())
            embeddings = response_body.get('embeddings', [])
            
            return embeddings
            
        except Exception as e:
            print(f"[CohereEmbeddings] Error calling Bedrock: {e}")
            raise
    
    def encode_query(
        self,
        query: str,
        normalize: bool = True
    ) -> np.ndarray:
        """
        Encode a search query (uses input_type='search_query').
        
        Args:
            query: Query text to embed
            normalize: Whether to normalize the embedding
        
        Returns:
            Query embedding as numpy array
        """
        return self.encode(
            query,
            input_type="search_query",
            normalize=normalize
        )
    
    def encode_documents(
        self,
        documents: List[str],
        normalize: bool = True,
        batch_size: int = 96
    ) -> np.ndarray:
        """
        Encode documents for storage (uses input_type='search_document').
        
        Args:
            documents: List of document texts to embed
            normalize: Whether to normalize embeddings
            batch_size: Batch size for API calls
        
        Returns:
            Document embeddings as numpy array
        """
        return self.encode(
            documents,
            input_type="search_document",
            normalize=normalize,
            batch_size=batch_size
        )
    
    def similarity(
        self,
        embedding1: np.ndarray,
        embedding2: np.ndarray
    ) -> float:
        """
        Calculate cosine similarity between two embeddings.
        
        Args:
            embedding1: First embedding
            embedding2: Second embedding
        
        Returns:
            Cosine similarity score
        """
        # Flatten if needed
        e1 = embedding1.flatten()
        e2 = embedding2.flatten()
        
        # Cosine similarity
        return float(np.dot(e1, e2) / (np.linalg.norm(e1) * np.linalg.norm(e2)))


def create_embeddings_client(
    aws_access_key_id: Optional[str] = None,
    aws_secret_access_key: Optional[str] = None,
    region_name: str = "us-east-1"
) -> CohereEmbeddings:
    """
    Factory function to create a Cohere embeddings client.
    
    Args:
        aws_access_key_id: AWS access key
        aws_secret_access_key: AWS secret key
        region_name: AWS region
    
    Returns:
        CohereEmbeddings instance
    """
    return CohereEmbeddings(
        aws_access_key_id=aws_access_key_id,
        aws_secret_access_key=aws_secret_access_key,
        region_name=region_name
    )


# For backward compatibility with sentence-transformers API
class SentenceTransformerCompatible:
    """
    Wrapper class that provides sentence-transformers compatible API
    for the Cohere embeddings client.
    """
    
    def __init__(self, embeddings_client: CohereEmbeddings):
        self.client = embeddings_client
        self.embedding_dimension = embeddings_client.dimension
    
    def encode(
        self,
        sentences: Union[str, List[str]],
        convert_to_numpy: bool = True,
        normalize_embeddings: bool = True,
        **kwargs
    ) -> np.ndarray:
        """
        Encode sentences (sentence-transformers compatible API).
        """
        return self.client.encode(
            sentences,
            normalize=normalize_embeddings
        )
