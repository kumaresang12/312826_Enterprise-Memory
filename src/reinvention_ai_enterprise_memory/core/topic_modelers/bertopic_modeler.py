"""
BERTopic Modeler
Topic modeling using BERTopic with UMAP and HDBSCAN
"""

from typing import List, Any
import logging

from src.reinvention_ai_enterprise_memory.core.topic_modelers.base_topic_modeler import BaseTopicModeler

logger = logging.getLogger(__name__)


class BERTopicModeler(BaseTopicModeler):
    """BERTopic-based topic modeler"""
    
    def __init__(
        self,
        n_neighbors: int = 15,
        n_components: int = 5,
        min_cluster_size: int = 5,
        ngram_range: tuple = (1, 2),
        max_features: int = 5000
    ):
        """
        Initialize BERTopic modeler
        
        Args:
            n_neighbors: UMAP n_neighbors parameter
            n_components: UMAP n_components parameter
            min_cluster_size: HDBSCAN min_cluster_size parameter
            ngram_range: CountVectorizer ngram_range
            max_features: CountVectorizer max_features
        """
        self.n_neighbors = n_neighbors
        self.n_components = n_components
        self.min_cluster_size = min_cluster_size
        self.ngram_range = ngram_range
        self.max_features = max_features
    
    def fit(self, embeddings: List[List[float]], docs: List[str]) -> Any:
        """
        Fit BERTopic model
        
        Args:
            embeddings: List of embedding vectors
            docs: List of document texts
            
        Returns:
            Fitted BERTopic model
        """
        try:
            from bertopic import BERTopic
            from umap import UMAP
            from hdbscan import HDBSCAN
            from sklearn.feature_extraction.text import CountVectorizer
            
            # Configure UMAP
            umap_model = UMAP(
                n_neighbors=self.n_neighbors,
                n_components=self.n_components,
                min_dist=0.0,
                metric='cosine',
                random_state=42
            )
            
            # Configure vectorizer
            vectorizer_model = CountVectorizer(
                stop_words="english",
                ngram_range=self.ngram_range,
                max_features=self.max_features
            )
            
            # Configure HDBSCAN
            hdbscan_model = HDBSCAN(
                min_cluster_size=self.min_cluster_size,
                min_samples=None,
                metric='euclidean',
                prediction_data=True
            )
            
            # Create and fit BERTopic model
            topic_model = BERTopic(
                umap_model=umap_model,
                hdbscan_model=hdbscan_model,
                vectorizer_model=vectorizer_model,
                calculate_probabilities=True
            ).fit(docs, embeddings=embeddings)
            
            logger.info("BERTopic modeling completed successfully")
            return topic_model
            
        except Exception as e:
            logger.error(f"Error in BERTopic modeling: {str(e)}", exc_info=True)
            raise
    
    def get_topics(self, model: Any) -> Any:
        """
        Get topics from BERTopic model
        
        Args:
            model: Fitted BERTopic model
            
        Returns:
            Topic information
        """
        return model.get_topic_info()
