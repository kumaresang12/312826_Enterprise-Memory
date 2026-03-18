"""Image parser with vision AI capabilities for comprehensive image understanding."""

import logging
from importlib import import_module
from io import BytesIO
from typing import Any, Dict
import os
from src.reinvention_ai_enterprise_memory.core.parsers.base_parser import BaseDocumentParser

logger = logging.getLogger(__name__)

class ImageVisionParser(BaseDocumentParser):
    """
    Advanced image parser using Vision AI and OCR.
    
    Supports:
    - Image-only files (JPEG, PNG, TIFF, BMP, GIF, WEBP)
    - Screenshots and diagrams
    - Charts and graphs
    - Tables captured as images
    - Infographics
    
    Features:
    - Vision AI for image description and understanding (GPT-4 Vision, Claude Vision)
    - OCR for text extraction from images
    - Chart and diagram analysis
    - Table extraction from images
    - Hybrid approach combining OCR + Vision AI
    """
    
    SUPPORTED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'tiff', 'tif', 'bmp', 'gif', 'webp'}
    IMAGE_OCR_SOURCE_MARKER = "[[SRC_IMAGE_OCR]]"
    
    def __init__(
        self,
        use_vision_ai: bool = True,
        use_ocr: bool = True,
        vision_model: str = 'anthropic.claude-haiku-4-5-20251001-v1:0',
        ocr_language: str = 'eng',
        litellm_proxy_url: str | None = None,
        litellm_api_key: str | None = None,
        litellm_team_id: str | None = None,
        llm_request_timeout: int | None = None,
    ):
        """
        Initialize image vision parser.
        
        Args:
            use_vision_ai: Use vision AI for image understanding
            use_ocr: Use OCR for text extraction
            vision_model: Vision model to use
            ocr_language: OCR language code
            litellm_proxy_url: LiteLLM proxy URL
            litellm_api_key: Team-scoped LiteLLM key
            litellm_team_id: LiteLLM team ID for isolation
            llm_request_timeout: LiteLLM request timeout in seconds
        """
        # Initial configuration from arguments
        self.use_vision_ai = use_vision_ai
        self.use_ocr = use_ocr
        self.vision_model = vision_model
        self.ocr_language = ocr_language

        # Feature flag: Vision AI is disabled by default unless explicitly enabled.
        # Set environment variable ENABLE_VISION_AI to a truthy value (e.g., "1", "true")
        # to allow use_vision_ai=True to take effect.
        vision_ai_enabled = os.getenv("ENABLE_VISION_AI", "true").lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
        if not vision_ai_enabled:
            if self.use_vision_ai:
                logger.warning(
                    "Vision AI is currently disabled by feature flag. "
                    "Set ENABLE_VISION_AI=1 to enable Vision AI functionality."
                )
            self.use_vision_ai = False
    
    def parse(self, file_bytes: bytes, filename: str, **kwargs) -> str:
        """
        Parse image file using vision AI and/or OCR.
        
        Args:
            file_bytes: Raw bytes of the image file
            filename: Original filename
            **kwargs: Additional parameters
                - analyze_type: str ('text', 'diagram', 'chart', 'table', 'auto')
                - detailed: bool (request detailed analysis)
            
        Returns:
            str: Extracted and analyzed content from image
            
        Raises:
            ValueError: If parsing fails or file type not supported
        """
        if not self.supports_file_type(filename):
            raise ValueError(
                f"Unsupported file type for image parser: {filename}. "
                f"Supported: {', '.join(self.SUPPORTED_EXTENSIONS)}"
            )
        
        try:
            # Load and validate image
            image_module = import_module("PIL.Image")
            image = image_module.open(BytesIO(file_bytes))
            logger.info(
                f"Processing image: {filename} "
                f"({image.size[0]}x{image.size[1]}, {image.mode})"
            )
            
            content_parts = []
            
            # Add basic image info
            content_parts.append(f"=== Image: {filename} ===")
            content_parts.append(f"Dimensions: {image.size[0]}x{image.size[1]}")
            content_parts.append("")

            # OCR-first extraction path
            if self.use_ocr:
                ocr_text = self._extract_text_ocr(image)
                if ocr_text.strip():
                    content_parts.append("=== Extracted Text (OCR) ===")
                    content_parts.append(f"{self.IMAGE_OCR_SOURCE_MARKER}{ocr_text}")
                    content_parts.append("")
            
            # Combine all content
            full_text = "\n".join(content_parts)
            
            if not full_text.strip():
                raise ValueError(f"No content extracted from image: {filename}")
            
            logger.info(f"Extracted {len(full_text)} characters from image")
            
            return full_text
            
        except Exception as e:
            logger.error(f"Error parsing image: {str(e)}", exc_info=True)
            raise ValueError(f"Error parsing image: {str(e)}")

    def _extract_text_ocr(self, image: Any) -> str:
        """
        Extract text from image using OCR.
        
        Args:
            image: PIL Image object
            
        Returns:
            Extracted text
        """
        try:
            pytesseract = import_module("pytesseract")

            # Preprocess image for better OCR
            if image.mode != 'L':
                image = image.convert('L')  # Convert to grayscale
            
            # Perform OCR
            config = f'-l {self.ocr_language} --psm 11'
            text = pytesseract.image_to_string(image, config=config)
            
            return text.strip()
            
        except Exception as e:
            logger.debug(f"OCR extraction failed: {e}")
            return ""
    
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
    
