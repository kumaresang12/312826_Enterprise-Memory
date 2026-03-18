"""Tesseract OCR parser for scanned documents, images, forms, and tables."""

import logging
from importlib import import_module
from io import BytesIO
from typing import Any

from src.reinvention_ai_enterprise_memory.core.parsers.base_parser import BaseDocumentParser

logger = logging.getLogger(__name__)


try:
    import pytesseract
    HAS_TESSERACT = True
except ImportError:
    HAS_TESSERACT = False
    logger.warning(
        "pytesseract not available. Install with: pip install pytesseract. "
        "Also ensure tesseract-ocr is installed on your system."
    )


class TesseractDocumentParser(BaseDocumentParser):
    """Document parser using OCR (Tesseract only)."""

    SUPPORTED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'tiff', 'tif', 'bmp', 'gif', 'webp'}

    def __init__(self, language: str = 'eng', psm: int = 3):
        self.language = language
        self.psm = psm

    def parse(self, file_bytes: bytes, filename: str, **kwargs) -> str:
        if not self.supports_file_type(filename):
            raise ValueError(
                f"Unsupported file type for OCR: {filename}. "
                f"Supported: {', '.join(self.SUPPORTED_EXTENSIONS)} and pdf"
            )

        extension = self.get_file_extension(filename)
        if extension == 'pdf':
            return self._parse_scanned_pdf(file_bytes, **kwargs)
        return self._parse_image(file_bytes)

    def _parse_scanned_pdf(self, file_bytes: bytes, **kwargs) -> str:
        dpi = kwargs.get('dpi', 300)
        try:
            pdf2image = import_module("pdf2image")
        except ImportError as e:
            raise ValueError(
                "pdf2image is required for scanned PDF OCR. Install with: pip install pdf2image"
            ) from e

        images = pdf2image.convert_from_bytes(file_bytes, dpi=dpi, fmt='jpeg')
        text_parts = []
        for page_num, image in enumerate(images, start=1):
            page_text = self._extract_text_from_image(image)
            if page_text.strip():
                text_parts.append(f"=== Page {page_num} ===\n{page_text}")
        return "\n\n".join(text_parts)

    def _parse_image(self, file_bytes: bytes) -> str:
        try:
            pil_image = import_module("PIL.Image")
        except ImportError as e:
            raise ValueError("Pillow is required for image OCR. Install with: pip install Pillow") from e

        image = pil_image.open(BytesIO(file_bytes))
        if image.mode != 'L':
            image = image.convert('L')
        return self._extract_text_from_image(image)

    def _extract_text_from_image(self, image: Any) -> str:
        if HAS_TESSERACT:
            try:
                config = f'--psm {self.psm} -l {self.language}'
                return pytesseract.image_to_string(image, config=config)
            except Exception as e:
                raise ValueError(
                    "tesseract is not installed or it's not in your PATH. "
                    "Install tesseract-ocr in the runtime image."
                ) from e

        raise ValueError(
            "No OCR engine available. Install pytesseract+tesseract-ocr."
        )

    def supports_file_type(self, filename: str) -> bool:
        extension = self.get_file_extension(filename)
        return extension in self.SUPPORTED_EXTENSIONS or extension == 'pdf'
