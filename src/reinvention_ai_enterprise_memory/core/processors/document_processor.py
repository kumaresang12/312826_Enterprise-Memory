"""
ETL Processing Service
Handles document processing, chunking, embedding generation, and topic modeling
"""

import logging
from typing import List, Dict, Any, Optional
import random
import string

from src.reinvention_ai_enterprise_memory.core.chunkers import ChunkerFactory
from src.reinvention_ai_enterprise_memory.core.topic_modelers import TopicModelerFactory
from src.reinvention_ai_enterprise_memory.core.parsers import DocumentParserFactory
from src.reinvention_ai_enterprise_memory.core.parsers.document_type_detector import (
    DocumentTypeDetector,
)
# Imported from the module (not the package) to avoid a circular import:
# processors/__init__.py imports document_processor before markdown_processor.
from src.reinvention_ai_enterprise_memory.core.processors.markdown_processor import (
    MarkdownProcessor,
)

logger = logging.getLogger(__name__)


class DocumentProcessor:
    """Document processing utilities"""
    
    @staticmethod
    def read_document_from_bytes(
        file_content: bytes,
        filename: str,
        parser_kwargs: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Read document content from bytes using appropriate parser.
        Automatically detects file type and uses the correct parser.
        
        Supported formats:
        - PDF, DOCX, DOC, TXT (via Fitz parser)
        - XLSX, XLS, XLSM (via Excel parser)
        
        Args:
            file_content: File content as bytes
            filename: Original filename to determine type
            
        Returns:
            Extracted text content
        """
        try:
            logger.info(f"Determining appropriate parser for: {filename}")
            parser_kwargs = parser_kwargs or {}

            doc_type, content_format = DocumentTypeDetector.detect_document_type(
                file_content,
                filename,
            )
            recommended_strategy = DocumentTypeDetector.recommend_parser_strategy(
                doc_type,
                content_format,
            )

            strategy_aliases = {
                "ocr": "tesseract",
            }
            parser_strategy = strategy_aliases.get(recommended_strategy, recommended_strategy)

            file_extension = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''
            if file_extension in {'tif', 'tiff'}:
                parser_strategy = "tesseract"

            strategy_parser_kwargs = {
                "image": parser_kwargs,
                "multimodal": parser_kwargs,
                "fitz": parser_kwargs,
                "html": parser_kwargs,
                "powerpoint": parser_kwargs,
            }.get(parser_strategy, {})

            try:
                parser = DocumentParserFactory.create_parser(
                    parser_strategy,
                    **strategy_parser_kwargs,
                )
            except Exception as e:
                logger.exception(f"Parser creation failed for strategy {parser_strategy}, falling back to 'fitz'. Exception: {e}")
                parser = DocumentParserFactory.get_parser_for_file(
                    filename,
                    preferred_strategy='fitz',
                    **parser_kwargs,
                )

            logger.info(f"Using parser: {parser.__class__.__name__} for {filename}")
            
            # Parse the document
            full_text = parser.parse(file_content, filename)
            
            logger.info(f"Extracted {len(full_text)} characters from {filename}")
            
            return full_text
            
        except Exception as e:
            logger.error(f"Error reading document: {str(e)}", exc_info=True)
            raise


class TopicModeler:
    """Topic modeling wrapper (deprecated - use TopicModelerFactory)"""
    
    @staticmethod
    def perform_topic_modeling(
        embeddings: List[List[float]], 
        docs: List[str],
        strategy: str = "bertopic",
        **kwargs
    ):
        """
        Perform topic modeling using specified strategy
        
        Args:
            embeddings: List of embeddings
            docs: List of documents
            strategy: Topic modeling strategy to use
            **kwargs: Additional parameters for the modeler
            
        Returns:
            Fitted topic model
        """
        try:
            logger.info(f"Performing topic modeling with strategy: {strategy}")
            modeler = TopicModelerFactory.create_modeler(strategy, **kwargs)
            topic_model = modeler.fit(embeddings, docs)
            return topic_model
            
        except Exception as e:
            logger.error(f"Error in topic modeling: {str(e)}", exc_info=True)
            raise


class ETLProcessor:
    """Main ETL processor"""

    TEXT_SOURCE_MARKER = "[[SRC_TEXT]]"
    IMAGE_OCR_SOURCE_MARKER = "[[SRC_IMAGE_OCR]]"
    
    @staticmethod
    def process_document(
        file_content: bytes,
        filename: str,
        chunking_strategy: str = "paragraph",
        chunking_params: Optional[Dict[str, Any]] = None,
        parser_kwargs: Optional[Dict[str, Any]] = None,
        preprocess_markdown: bool = False,
        preprocess_params: Optional[Dict[str, Any]] = None,
        docling_metadata: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Process document through ETL pipeline

        Args:
            file_content: File content as bytes
            filename: Original filename
            chunking_strategy: Chunking strategy to use
            chunking_params: Parameters for the chunking strategy
            parser_kwargs: Parameters forwarded to the document parser
            preprocess_markdown: When True, run the Docling/MarkItDown markdown
                pre-processing step on the parser output before chunking
                (clean output, normalize heading hierarchy, extract document
                metadata, isolate atomic blocks). Off by default so existing
                (e.g. fitz plain-text) flows are unaffected.
            preprocess_params: Constructor kwargs for MarkdownProcessor
            docling_metadata: Optional parser metadata (author, creation date)
                used to enrich the document-level metadata payload.

        Returns:
            List of processed topics with chunks
        """
        try:
            # Step 1: Extract text from document
            logger.info(f"Processing document: {filename}")
            text = DocumentProcessor.read_document_from_bytes(
                file_content,
                filename,
                parser_kwargs=parser_kwargs,
            )

            # Step 1b: Post-process parser markdown before chunking.
            # Cleans layout artifacts, normalizes headings, extracts
            # document metadata, and isolates atomic blocks (table/code/figure).
            document_metadata: Dict[str, Any] = {}
            atomic_blocks = []
            if preprocess_markdown:
                processor = MarkdownProcessor(**(preprocess_params or {}))
                processed = processor.process(
                    text,
                    filename,
                    docling_metadata=docling_metadata,
                )
                text = processed.markdown
                document_metadata = processed.metadata
                atomic_blocks = processed.blocks
                logger.info(
                    f"Pre-processed markdown: {len(atomic_blocks)} atomic block(s) isolated"
                )

            # Step 2: Get appropriate chunker
            logger.info(f"Using chunking strategy: {chunking_strategy}")
            chunker = ChunkerFactory.create_chunker(chunking_strategy)

            # Step 3: Chunk the text
            if chunking_params is None:
                chunking_params = {}

            chunks = chunker.chunk_text(text, **chunking_params)
            logger.info(f"Created {len(chunks)} chunks")

            if not chunks and not atomic_blocks:
                logger.warning("No chunks created from document")
                return []

            # Convert simple string chunks to structured format
            # Following ReferenceETL pattern: simple chunks first, IDs added later by orchestrator
            structured_chunks = []
            default_chunk_source = ETLProcessor._default_chunk_source(file_content, filename)
            for i, chunk_text in enumerate(chunks):
                chunk_source = ETLProcessor._classify_chunk_source(
                    chunk_text,
                    default_source=default_chunk_source,
                )
                cleaned_chunk_text = ETLProcessor._strip_source_markers(chunk_text)
                structured_chunks.append({
                    'chunk_id': f"chunk-{i+1:03d}",  # chunk-001, chunk-002, etc.
                    'chunk_text': cleaned_chunk_text,
                    'page_number': None,  # Can be extracted if parser supports it
                    'content_source': chunk_source,
                    'chunk_type': 'text',
                    'document_metadata': document_metadata,
                })

            # Step 4 (cont.): emit each isolated atomic block as its own typed
            # chunk so tables/code/figures are never split mid-structure.
            for j, block in enumerate(atomic_blocks):
                structured_chunks.append({
                    'chunk_id': f"chunk-{len(chunks) + j + 1:03d}",
                    'chunk_text': block.content,
                    'page_number': None,
                    'content_source': default_chunk_source,
                    'chunk_type': block.block_type,
                    'raw_markdown': block.raw_markdown,
                    'block_metadata': block.metadata,
                    'document_metadata': document_metadata,
                })

            logger.info(f"Structured {len(structured_chunks)} chunks")
            return structured_chunks

        except Exception as e:
            logger.error(f"Error processing document: {str(e)}", exc_info=True)
            raise

    @staticmethod
    def _strip_source_markers(text: str) -> str:
        return (
            text.replace(ETLProcessor.TEXT_SOURCE_MARKER, "")
            .replace(ETLProcessor.IMAGE_OCR_SOURCE_MARKER, "")
            .strip()
        )

    @staticmethod
    def _classify_chunk_source(chunk_text: str, default_source: str = "text") -> str:
        has_text = ETLProcessor.TEXT_SOURCE_MARKER in chunk_text
        has_image_ocr = ETLProcessor.IMAGE_OCR_SOURCE_MARKER in chunk_text

        if has_text and has_image_ocr:
            return "mixed"
        if has_image_ocr:
            return "image_ocr"
        if has_text:
            return "text"
        return default_source

    @staticmethod
    def _default_chunk_source(file_content: bytes, filename: str) -> str:
        try:
            doc_type, content_format = DocumentTypeDetector.detect_document_type(file_content, filename)
            strategy = DocumentTypeDetector.recommend_parser_strategy(doc_type, content_format)
            if strategy == "ocr":
                return "image_ocr"
        except Exception:
            pass
        return "text"
    
    @staticmethod
    def format_response(
        chunks: List[str],
        embeddings: List[List[float]],
        topic_model,
        filename: str
    ) -> List[Dict[str, Any]]:
        """
        Format ETL response with topics, chunks, and embeddings
        
        Args:
            chunks: List of text chunks
            embeddings: List of embeddings
            topic_model: BERTopic model
            filename: Original filename
            
        Returns:
            Formatted response data
        """
        try:
            import numpy as np
            
            # Get document and topic info
            document_info = topic_model.get_document_info(chunks)
            topics_info = topic_model.get_topic_info()
            
            response_data = []
            
            for topic_id in document_info['Topic'].unique():
                # Get chunks for this topic
                topic_chunk_indices = document_info[document_info['Topic'] == topic_id].index.tolist()
                topic_chunks = [chunks[i] for i in topic_chunk_indices]
                
                # Get embeddings for this topic
                topic_embeddings = [
                    embeddings[i].tolist() if isinstance(embeddings[i], np.ndarray) else embeddings[i]
                    for i in topic_chunk_indices
                ]
                
                # Generate topic ID
                random_string = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
                formatted_topic_id = f"DOC-ID-{random_string}"
                
                # Get topic name
                topic_name = topics_info[topics_info['Topic'] == topic_id]['Name'].iloc[0]
                topic_name = topic_name.split('_', 1)[1] if '_' in topic_name else topic_name
                
                # Create chunk data
                chunk_data = []
                for i, (chunk, embedding) in enumerate(zip(topic_chunks, topic_embeddings)):
                    chunk_id = f"{formatted_topic_id}-CHUNK-{i+1}"
                    chunk_data.append({
                        "chunk_id": chunk_id,
                        "chunk_text": chunk,
                        "chunk_embedding": embedding
                    })
                
                topic_data = {
                    "KB_name": filename,
                    "document_id": formatted_topic_id,
                    "document_name": topic_name,
                    "document_chunks": chunk_data
                }
                response_data.append(topic_data)
            
            logger.info(f"Formatted {len(response_data)} topics")
            return response_data
            
        except Exception as e:
            logger.error(f"Error formatting response: {str(e)}", exc_info=True)
            raise
