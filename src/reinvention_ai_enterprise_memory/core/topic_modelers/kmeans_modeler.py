"""
KMeans Clustering Topic Modeler
Simple clustering-based topic modeling using KMeans
"""

from typing import List, Any
import logging
import numpy as np

from src.reinvention_ai_enterprise_memory.core.topic_modelers.base_topic_modeler import BaseTopicModeler

logger = logging.getLogger(__name__)


class KMeansTopicModeler(BaseTopicModeler):
    """KMeans clustering-based topic modeler"""
    
    def __init__(
        self,
        n_clusters: int = 10,
        random_state: int = 42,
        max_iter: int = 300
    ):
        """
        Initialize KMeans modeler
        
        Args:
            n_clusters: Number of clusters/topics
            random_state: Random state for reproducibility
            max_iter: Maximum iterations
        """
        self.n_clusters = n_clusters
        self.random_state = random_state
        self.max_iter = max_iter
    
    def fit(self, embeddings: List[List[float]], docs: List[str]) -> Any:
        """
        Fit KMeans clustering model
        
        Args:
            embeddings: List of embedding vectors
            docs: List of document texts
            
        Returns:
            Fitted KMeans model with metadata
        """
        try:
            from sklearn.cluster import KMeans
            
            logger.info(f"Fitting KMeans with {self.n_clusters} clusters...")
            
            # Convert to numpy array
            X = np.array(embeddings)
            
            # Fit KMeans
            kmeans = KMeans(
                n_clusters=self.n_clusters,
                random_state=self.random_state,
                max_iter=self.max_iter,
                n_init=10
            )
            cluster_labels = kmeans.fit_predict(X)
            
            logger.info("KMeans clustering completed successfully")
            
            return {
                'model': kmeans,
                'labels': cluster_labels,
                'docs': docs
            }
            
        except Exception as e:
            logger.error(f"Error in KMeans clustering: {str(e)}", exc_info=True)
            raise
    
    def get_topics(self, model: Any) -> Any:
        """
        Get topics from KMeans model
        
        Args:
            model: Fitted KMeans model dict
            
        Returns:
            Topic information
        """
        labels = model['labels']
        docs = model['docs']
        
        topics = []
        for cluster_id in range(self.n_clusters):
            cluster_docs = [doc for i, doc in enumerate(docs) if labels[i] == cluster_id]
            topics.append({
                'topic_id': cluster_id,
                'doc_count': len(cluster_docs),
                'sample_docs': cluster_docs[:3] if cluster_docs else []
            })
        
        return topics
