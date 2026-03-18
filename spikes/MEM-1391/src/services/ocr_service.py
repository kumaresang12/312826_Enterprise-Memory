"""
OCR Service for Image Text Extraction
Extracts text from images using Tesseract OCR
"""

import logging
import pytesseract
from PIL import Image
from io import BytesIO
from typing import Optional

logger = logging.getLogger(__name__)


class OCRService:
    """Service for extracting text from images using Tesseract OCR"""
    
    def __init__(self, tesseract_cmd: Optional[str] = None, lang: str = "eng"):
        """
        Initialize OCR Service
        
        Args:
            tesseract_cmd: Path to tesseract executable
                          Default: None (uses system PATH)
                          In Docker: /usr/bin/tesseract
                          In Windows: C:/Program Files/Tesseract-OCR/tesseract.exe
            lang: Language for OCR (default: eng)
                  Multiple languages: 'eng+fra+deu'
        """
        self.lang = lang
        
        # Set tesseract command path if provided
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
            logger.info(f"✓ Tesseract path set to: {tesseract_cmd}")
        else:
            # In Docker, tesseract should be in PATH after apt-get install
            logger.info("✓ Using system PATH for Tesseract")
        
        logger.info(f"✓ Initialized OCRService with language: {self.lang}")
        
        # Verify tesseract is available
        try:
            version = pytesseract.get_tesseract_version()
            logger.info(f"✓ Tesseract version: {version}")
        except Exception as e:
            logger.error(f"❌ Tesseract not found or not working: {e}")
            raise RuntimeError(f"Tesseract OCR is not available: {e}")
    
    def extract_text_from_bytes(self, image_bytes: bytes, config: str = "") -> str:
        """
        Extract text from image bytes
        
        Args:
            image_bytes: Image data as bytes
            config: Additional Tesseract configuration
                   Examples: '--psm 6' (single block), '--psm 3' (auto)
        
        Returns:
            Extracted text as string
        """
        try:
            # Open image from bytes
            image = Image.open(BytesIO(image_bytes))
            
            # Log image details
            logger.info(f"🔄 OCR processing: format={image.format}, size={image.size}, mode={image.mode}")
            
            # Perform OCR
            text = pytesseract.image_to_string(
                image,
                lang=self.lang,
                config=config
            )
            
            # Clean up text
            text = text.strip()
            
            logger.info(f"✓ Extracted {len(text)} characters")
            logger.debug(f"Extracted text preview: {text[:100]}...")
            
            return text
            
        except Exception as e:
            logger.error(f"❌ OCR extraction failed: {e}", exc_info=True)
            raise RuntimeError(f"Failed to extract text from image: {e}")
    
    def extract_text_with_confidence(self, image_bytes: bytes) -> dict:
        """
        Extract text with confidence scores
        
        Args:
            image_bytes: Image data as bytes
        
        Returns:
            Dictionary with text and confidence data
        """
        try:
            image = Image.open(BytesIO(image_bytes))
            
            # Get detailed OCR data
            data = pytesseract.image_to_data(
                image,
                lang=self.lang,
                output_type=pytesseract.Output.DICT
            )
            
            # Extract text and calculate average confidence
            texts = []
            confidences = []
            
            for i, text in enumerate(data['text']):
                if text.strip():  # Only non-empty text
                    texts.append(text)
                    conf = data['conf'][i]
                    if conf != -1:  # Valid confidence
                        confidences.append(conf)
            
            full_text = ' '.join(texts)
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0
            
            logger.info(f"✓ Extracted {len(texts)} words, avg confidence: {avg_confidence:.2f}%")
            
            return {
                "text": full_text,
                "word_count": len(texts),
                "average_confidence": avg_confidence,
                "words": texts,
                "confidences": confidences
            }
            
        except Exception as e:
            logger.error(f"❌ OCR extraction with confidence failed: {e}", exc_info=True)
            raise RuntimeError(f"Failed to extract text with confidence: {e}")
    
    def is_text_present(self, image_bytes: bytes, min_confidence: float = 50.0) -> bool:
        """
        Check if meaningful text is present in the image
        
        Args:
            image_bytes: Image data as bytes
            min_confidence: Minimum confidence threshold
        
        Returns:
            True if text found with sufficient confidence
        """
        try:
            result = self.extract_text_with_confidence(image_bytes)
            
            has_text = (
                len(result['text'].strip()) > 0 and
                result['average_confidence'] >= min_confidence
            )
            
            logger.info(f"Text present: {has_text} (confidence: {result['average_confidence']:.2f}%)")
            return has_text
            
        except Exception as e:
            logger.warning(f"Error checking text presence: {e}")
            return False
