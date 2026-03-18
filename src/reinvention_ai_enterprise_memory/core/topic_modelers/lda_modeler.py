"""
LDA Topic Modeler
Topic modeling using Latent Dirichlet Allocation
"""

from typing import List, Any
import logging

from src.reinvention_ai_enterprise_memory.core.topic_modelers.base_topic_modeler import BaseTopicModeler

logger = logging.getLogger(__name__)


class LDATopicModeler(BaseTopicModeler):
    """LDA-based topic modeler (placeholder for future)"""
    
    def __init__(
        self,
        n_topics: int = 10,
        max_iter: int = 100,
        random_state: int = 42
    ):
        """
        Initialize LDA modeler
        
        Args:
            n_topics: Number of topics
            max_iter: Maximum iterations
            random_state: Random state for reproducibility
        """
        self.n_topics = n_topics
        self.max_iter = max_iter
        self.random_state = random_state
    
    def fit(self, embeddings: List[List[float]], docs: List[str]) -> Any:
        """
        Fit LDA model
        
        Args:
            embeddings: List of embedding vectors (not used in LDA)
            docs: List of document texts
            
        Returns:
            Fitted LDA model
        """
        try:
            from sklearn.decomposition import LatentDirichletAllocation
            from sklearn.feature_extraction.text import CountVectorizer
            
            logger.info("Fitting LDA topic model...")
            
            # Vectorize documents
            vectorizer = CountVectorizer(
                max_features=1000,
                stop_words='english'
            )
            doc_term_matrix = vectorizer.fit_transform(docs)
            
            # Fit LDA
            lda_model = LatentDirichletAllocation(
                n_components=self.n_topics,
                max_iter=self.max_iter,
                random_state=self.random_state
            )
            lda_model.fit(doc_term_matrix)
            
            logger.info("LDA modeling completed successfully")
            
            # Store vectorizer with model for later use
            return {
                'model': lda_model,
                'vectorizer': vectorizer,
                'doc_term_matrix': doc_term_matrix
            }
            
        except Exception as e:
            logger.error(f"Error in LDA modeling: {str(e)}", exc_info=True)
            raise
    
    def get_topics(self, model: Any) -> Any:
        """
        Get topics from LDA model
        
        Args:
            model: Fitted LDA model dict
            
        Returns:
            Topic information
        """
        lda = model['model']
        vectorizer = model['vectorizer']
        
        # Get feature names
        feature_names = vectorizer.get_feature_names_out()
        
        topics = []
        for topic_idx, topic in enumerate(lda.components_):
            top_indices = topic.argsort()[-10:][::-1]
            top_words = [feature_names[i] for i in top_indices]
            topics.append({
                'topic_id': topic_idx,
                'words': top_words
            })
        
        return topics
