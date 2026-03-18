"""
Text Embedding Service
Generates embeddings for text using models via LiteLLM Proxy
Supports: Cohere embed-multilingual-v3, etc.
"""

import os
import logging
import requests
from typing import List, Optional, Union

logger = logging.getLogger(__name__)


class TextEmbeddingService:
    """Service for generating text embeddings via LiteLLM Proxy"""
    
    def __init__(
        self,
        proxy_url: str = None,
        api_key: str = None,
        model: str = "cohere.embed-multilingual-v3"
    ):
        """
        Initialize Text Embedding Service
        
        Args:
            proxy_url: LiteLLM proxy URL (default: from env or http://localhost:4000)
            api_key: API key for proxy
            model: Text embedding model 
                   Options: cohere.embed-multilingual-v3, text-embedding-ada-002, etc.
        """
        self.proxy_url = proxy_url or os.getenv("LITELLM_PROXY_URL", "http://localhost:4000")
        self.api_key = api_key or os.getenv("LITELLM_API_KEY")
        self.model = model
        
        # Ensure proxy URL doesn't have trailing slash
        self.proxy_url = self.proxy_url.rstrip('/')
        
        logger.info(f"✓ Initialized TextEmbeddingService:")
        logger.info(f"  - Proxy: {self.proxy_url}")
        logger.info(f"  - Model: {self.model}")
        logger.info(f"  - API Key: {'Set' if self.api_key else 'Not Set'}")
    
    def generate_embedding(self, text: str) -> List[float]:
        """
        Generate embedding for a single text
        
        Args:
            text: Input text string
            
        Returns:
            Embedding vector as list of floats
        """
        try:
            if not text or not text.strip():
                raise ValueError("Input text cannot be empty")
            
            # Prepare request headers
            headers = {
                "Content-Type": "application/json",
                "accept": "application/json"
            }
            if self.api_key:
                headers["x-litellm-api-key"] = self.api_key
            
            # Prepare payload for text embedding
            payload = {
                "model": self.model,
                "input": text,
                "timeout": 300
            }
            
            logger.debug(f"Generating embedding for text (length={len(text)})")
            
            # Make request to LiteLLM embeddings endpoint
            url = f"{self.proxy_url}/embeddings"
            logger.debug(f"Sending request to {url}")
            
            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=60
            )
            
            # Log response for debugging
            logger.debug(f"Response status: {response.status_code}")
            if response.status_code != 200:
                logger.error(f"Error response: {response.text}")
                response.raise_for_status()
            
            # Parse response
            result = response.json()
            logger.debug(f"Response keys: {result.keys()}")
            
            # Extract embedding from response
            # Standard OpenAI-compatible format
            if "data" in result and len(result["data"]) > 0:
                embedding = result["data"][0]["embedding"]
                logger.info(f"✓ Generated embedding with dimension: {len(embedding)}")
                return embedding
            else:
                raise ValueError(f"Unexpected response format: {result}")
            
        except requests.exceptions.RequestException as e:
            logger.error(f"❌ Request to LiteLLM failed: {e}", exc_info=True)
            raise RuntimeError(f"Failed to generate embedding: {e}")
        except Exception as e:
            logger.error(f"❌ Embedding generation error: {e}", exc_info=True)
            raise
    
    def generate_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings for multiple texts
        
        Args:
            texts: List of input text strings
            
        Returns:
            List of embedding vectors
        """
        try:
            if not texts:
                raise ValueError("Input texts list cannot be empty")
            
            # Prepare request headers
            headers = {
                "Content-Type": "application/json",
                "accept": "application/json"
            }
            if self.api_key:
                headers["x-litellm-api-key"] = self.api_key
            
            # Prepare payload for batch embedding
            payload = {
                "model": self.model,
                "input": texts,
                "timeout": 300
            }
            
            logger.info(f"Generating embeddings for {len(texts)} texts")
            
            # Make request to LiteLLM embeddings endpoint
            url = f"{self.proxy_url}/embeddings"
            
            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=120
            )
            
            if response.status_code != 200:
                logger.error(f"Error response: {response.text}")
                response.raise_for_status()
            
            # Parse response
            result = response.json()
            
            # Extract embeddings from response
            if "data" in result:
                embeddings = [item["embedding"] for item in result["data"]]
                logger.info(f"✓ Generated {len(embeddings)} embeddings")
                return embeddings
            else:
                raise ValueError(f"Unexpected response format: {result}")
            
        except requests.exceptions.RequestException as e:
            logger.error(f"❌ Batch request to LiteLLM failed: {e}", exc_info=True)
            raise RuntimeError(f"Failed to generate batch embeddings: {e}")
        except Exception as e:
            logger.error(f"❌ Batch embedding generation error: {e}", exc_info=True)
            raise
    
    def get_embedding_dimension(self) -> Optional[int]:
        """
        Get the embedding dimension for the model
        
        Returns:
            Embedding dimension or None if unable to determine
        """
        try:
            # Generate a test embedding to get dimension
            test_embedding = self.generate_embedding("test")
            return len(test_embedding)
        except Exception as e:
            logger.warning(f"Unable to determine embedding dimension: {e}")
            return None
