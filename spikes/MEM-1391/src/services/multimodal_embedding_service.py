"""
Multimodal Embedding Service for Images
Generates embeddings for images using multimodal models via LiteLLM Proxy
Supports: Amazon Titan Multimodal, Cohere embed-v4:0
"""

import os
import logging
import requests
from typing import List, Optional

logger = logging.getLogger(__name__)


class MultimodalEmbeddingService:
    """Service for generating multimodal embeddings via LiteLLM Proxy"""
    
    def __init__(
        self,
        proxy_url: str = None,
        api_key: str = None,
        model: str = "bedrock-titan-multimodal"
    ):
        """
        Initialize Multimodal Embedding Service
        
        Args:
            proxy_url: LiteLLM proxy URL (default: from env or http://localhost:4000)
            api_key: API key for proxy
            model: Multimodal embedding model 
                   Options: bedrock-titan-multimodal, cohere.embed-v4:0
        """
        self.proxy_url = proxy_url or os.getenv("LITELLM_PROXY_URL", "http://localhost:4000")
        self.api_key = api_key or os.getenv("LITELLM_API_KEY")
        self.model = model
        
        # Ensure proxy URL doesn't have trailing slash
        self.proxy_url = self.proxy_url.rstrip('/')
        
        logger.info(f"✓ Initialized MultimodalEmbeddingService:")
        logger.info(f"  - Proxy: {self.proxy_url}")
        logger.info(f"  - Model: {self.model}")
        logger.info(f"  - API Key: {'Set' if self.api_key else 'Not Set'}")
    
    def generate_image_embedding(self, base64_image: str) -> List[float]:
        """
        Generate embedding for a single image
        
        Args:
            base64_image: Base64 encoded image string
            
        Returns:
            Embedding vector as list of floats
        """
        try:
            # Prepare request headers
            headers = {
                "Content-Type": "application/json",
                "accept": "application/json"
            }
            if self.api_key:
                headers["x-litellm-api-key"] = self.api_key
            
            # Prepare payload for multimodal embedding
            # Cohere embed-v4 via Bedrock - use data URI format
            # Format: data:image/jpeg;base64,{base64_string}
            data_uri = f"data:image/jpeg;base64,{base64_image}"
            
            payload = {
                "model": self.model,
                "input": data_uri,
                "timeout": 600
            }
            
            logger.debug(f"Payload: model={self.model}, data_uri_length={len(data_uri)}")
            
            # Make request to LiteLLM embeddings endpoint
            url = f"{self.proxy_url}/embeddings"
            logger.debug(f"Sending multimodal embedding request to {url}")
            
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
                logger.info(f"✓ Generated embedding with {len(embedding)} dimensions")
                return embedding
            else:
                logger.error(f"Unexpected response format: {result}")
                raise ValueError("No embedding data in response")
                
        except requests.exceptions.RequestException as e:
            logger.error(f"Request failed: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"Failed to generate image embedding: {str(e)}", exc_info=True)
            raise
    
    def generate_batch_embeddings(self, base64_images: List[str]) -> List[List[float]]:
        """
        Generate embeddings for multiple images
        
        Args:
            base64_images: List of base64 encoded image strings
            
        Returns:
            List of embedding vectors
        """
        try:
            headers = {
                "Content-Type": "application/json",
                "accept": "application/json"
            }
            if self.api_key:
                headers["x-litellm-api-key"] = self.api_key
            
            # Prepare batch payload - convert to data URIs
            inputs = [
                f"data:image/jpeg;base64,{img}"
                for img in base64_images
            ]
            
            payload = {
                "model": self.model,
                "input": inputs,
                "timeout": 600
            }
            
            url = f"{self.proxy_url}/embeddings"
            logger.info(f"Generating embeddings for {len(base64_images)} images")
            
            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=120
            )
            
            response.raise_for_status()
            result = response.json()
            
            # Extract all embeddings
            embeddings = [item["embedding"] for item in result["data"]]
            logger.info(f"✓ Generated {len(embeddings)} embeddings")
            
            return embeddings
            
        except Exception as e:
            logger.error(f"Failed to generate batch embeddings: {str(e)}", exc_info=True)
            raise
    
    def generate_text_image_embedding(self, text: str = None, base64_image: str = None) -> List[float]:
        """
        Generate embedding for text and image together (multimodal)
        
        Args:
            text: Optional text string
            base64_image: Optional base64 encoded image
            
        Returns:
            Combined multimodal embedding vector
        """
        if not text and not base64_image:
            raise ValueError("At least one of text or image must be provided")
        
        try:
            headers = {
                "Content-Type": "application/json",
                "accept": "application/json"
            }
            if self.api_key:
                headers["x-litellm-api-key"] = self.api_key
            
            # Build multimodal input
            inputs = []
            if text:
                inputs.append({"type": "text", "text": text})
            if base64_image:
                inputs.append({"type": "image", "image": base64_image})
            
            payload = {
                "model": self.model,
                "input": inputs,
                "timeout": 600
            }
            
            url = f"{self.proxy_url}/embeddings"
            logger.info(f"Generating multimodal embedding (text: {bool(text)}, image: {bool(base64_image)})")
            
            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=60
            )
            
            response.raise_for_status()
            result = response.json()
            
            embedding = result["data"][0]["embedding"]
            logger.info(f"✓ Generated multimodal embedding with {len(embedding)} dimensions")
            
            return embedding
            
        except Exception as e:
            logger.error(f"Failed to generate multimodal embedding: {str(e)}", exc_info=True)
            raise
