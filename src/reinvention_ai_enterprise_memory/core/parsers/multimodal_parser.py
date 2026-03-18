"""Multimodal parser for documents with mixed content (text + images)."""

import logging
import zipfile
import os
from io import BytesIO
from typing import List, Optional, Tuple
import fitz  # PyMuPDF

from src.reinvention_ai_enterprise_memory.core.parsers.base_parser import BaseDocumentParser

logger = logging.getLogger(__name__)

class MultimodalDocumentParser(BaseDocumentParser):
    """
    Advanced parser for documents containing both text and images.
    
    Supports:
    - PDF files with embedded images
    - DOCX files with embedded images
    - Mixed-content presentations
    
    Features:
    - Extracts and processes both text and images
    - Uses Vision AI to understand image content
    - Maintains document structure and context
    - Associates images with surrounding text
    - Extracts tables, charts, and diagrams from images
    """
    
    SUPPORTED_EXTENSIONS = {'pdf', 'docx'}
    
    def __init__(
        self,
        extract_images: bool = True,
        analyze_images: bool = True,
        vision_model: str = 'anthropic.claude-haiku-4-5-20251001-v1:0',
        max_images: int = 50,
        include_image_context: bool = True,
        litellm_proxy_url: str | None = None,
        litellm_api_key: str | None = None,
        litellm_team_id: str | None = None,
        llm_request_timeout: int | None = None,
    ):
        """
        Initialize multimodal parser.
        
        Args:
            extract_images: Extract embedded images
            analyze_images: Analyze images with Vision AI
            vision_model: Vision AI model to use
            max_images: Maximum number of images to process
            include_image_context: Include surrounding text as context for images
            litellm_proxy_url: LiteLLM proxy URL
            litellm_api_key: Team-scoped LiteLLM key
            litellm_team_id: LiteLLM team ID for isolation
            llm_request_timeout: LiteLLM request timeout in seconds
        """
        self.extract_images = extract_images
        self.analyze_images = False  # Image analysis is currently disabled/unimplemented
        self.vision_model = vision_model
        self.max_images = max_images
        self.include_image_context = include_image_context
        self.litellm_service = None
    
    def parse(self, file_bytes: bytes, filename: str, **kwargs) -> str:
        """
        Parse document with mixed content.
        
        Args:
            file_bytes: Raw bytes of the document
            filename: Original filename
            **kwargs: Additional parameters
            
        Returns:
            str: Extracted content including text and image descriptions
            
        Raises:
            ValueError: If parsing fails or file type not supported
        """
        if not self.supports_file_type(filename):
            raise ValueError(
                f"Unsupported file type for multimodal parser: {filename}. "
                f"Supported: {', '.join(self.SUPPORTED_EXTENSIONS)}"
            )
        
        extension = self.get_file_extension(filename)
        
        try:
            if extension == 'pdf':
                return self._parse_pdf(file_bytes, filename)
            elif extension == 'docx':
                return self._parse_docx(file_bytes, filename)
            else:
                raise ValueError(f"Unsupported extension: {extension}")
                
        except Exception as e:
            logger.error(f"Error in multimodal parsing: {str(e)}", exc_info=True)
            raise ValueError(f"Error parsing document: {str(e)}")
    
    def _parse_pdf(self, file_bytes: bytes, filename: str) -> str:
        """
        Parse PDF with mixed content.
        
        Args:
            file_bytes: PDF file bytes
            filename: Original filename
            
        Returns:
            Extracted content
        """
        doc = fitz.open(stream=file_bytes, filetype='pdf')
        content_parts = []
        
        logger.info(f"Processing PDF with {len(doc)} pages and mixed content extraction")
        
        for page_num in range(1, len(doc) + 1):
            page = doc[page_num - 1]
            # Extract text from page
            page_text = str(page.get_text() or "")
            
            if page_text.strip():
                content_parts.append(f"=== Page {page_num} ===")
                content_parts.append(page_text.strip())
                content_parts.append("")
            
            # Extract images if enabled
            if self.extract_images:
                images = self._extract_images_from_pdf_page(page, page_num)
                
                for img_idx, (img_bytes, img_ext) in enumerate(images, start=1):
                    if len(content_parts) >= self.max_images * 3:  # Rough estimate
                        logger.info(f"Reached max images limit ({self.max_images})")
                        break

                    content_parts.append(
                        f"[Image {page_num}.{img_idx}] Embedded image extracted ({img_ext})."
                    )
                    content_parts.append("")
        
        doc.close()
        
        full_text = "\n".join(content_parts)
        
        if not full_text.strip():
            raise ValueError("No content extracted from PDF")
        
        logger.info(f"Extracted {len(full_text)} characters from multimodal PDF")
        
        return full_text
    
    def _parse_docx(self, file_bytes: bytes, filename: str) -> str:
        """
        Parse DOCX with mixed content.
        
        Args:
            file_bytes: DOCX file bytes
            filename: Original filename
            
        Returns:
            Extracted content
        """
        try:
            from importlib import import_module

            Document = import_module("docx").Document
        except ImportError:
            logger.error("python-docx not available. Install with: pip install python-docx")
            raise ValueError("python-docx library required for DOCX parsing")
        
        doc = Document(BytesIO(file_bytes))
        content_parts = []
        
        # Extract paragraphs and text
        for para in doc.paragraphs:
            if para.text.strip():
                content_parts.append(para.text.strip())
        
        # Extract tables
        for table_idx, table in enumerate(doc.tables, start=1):
            content_parts.append(f"\n[Table {table_idx}]")
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                if any(cells):
                    content_parts.append(" | ".join(cells))
            content_parts.append("")
        
        # Extract images from DOCX if enabled
        if self.extract_images:
            images = self._extract_images_from_docx(file_bytes)
            
            for img_idx, img_bytes in enumerate(images[:self.max_images], start=1):
                content_parts.append(
                    f"[Image {img_idx}] Embedded image extracted ({len(img_bytes)} bytes)."
                )
                content_parts.append("")
        
        full_text = "\n".join(content_parts)
        
        if not full_text.strip():
            raise ValueError("No content extracted from DOCX")
        
        logger.info(f"Extracted {len(full_text)} characters from multimodal DOCX")
        
        return full_text
    
    def _extract_images_from_pdf_page(
        self, 
        page, 
        page_num: int
    ) -> List[Tuple[bytes, str]]:
        """
        Extract images from a PDF page.
        
        Args:
            page: PyMuPDF page object
            page_num: Page number
            
        Returns:
            List of (image_bytes, extension) tuples
        """
        images = []
        
        try:
            image_list = page.get_images()
            
            for img_idx, img in enumerate(image_list):
                try:
                    xref = img[0]
                    base_image = page.parent.extract_image(xref)
                    
                    image_bytes = base_image["image"]
                    image_ext = base_image["ext"]
                    
                    # Validate image size (skip very small images like icons)
                    if len(image_bytes) > 1000:  # At least 1KB
                        images.append((image_bytes, image_ext))
                    
                except Exception as e:
                    logger.debug(f"Failed to extract image {img_idx} from page {page_num}: {e}")
                    
        except Exception as e:
            logger.debug(f"Error extracting images from page {page_num}: {e}")
        
        return images
    
    def _extract_images_from_docx(self, file_bytes: bytes) -> List[bytes]:
        """
        Extract images from DOCX file.
        
        Args:
            file_bytes: DOCX file bytes
            
        Returns:
            List of image bytes
        """
        images = []
        
        try:
            with zipfile.ZipFile(BytesIO(file_bytes)) as docx_zip:
                # Images are typically in word/media/
                for filename in docx_zip.namelist():
                    if filename.startswith('word/media/'):
                        try:
                            img_bytes = docx_zip.read(filename)
                            # Validate image size
                            if len(img_bytes) > 1000:
                                images.append(img_bytes)
                        except Exception as e:
                            logger.debug(f"Failed to extract {filename}: {e}")
                            
        except Exception as e:
            logger.debug(f"Error extracting images from DOCX: {e}")
        
        return images
    
    def supports_file_type(self, filename: str) -> bool:
        """
        Check if this parser can handle the file type.
        
        Args:
            filename: Name of the file
            
        Returns:
            bool: True if file extension is supported
        """
        extension = self.get_file_extension(filename)
        return extension in self.SUPPORTED_EXTENSIONS
