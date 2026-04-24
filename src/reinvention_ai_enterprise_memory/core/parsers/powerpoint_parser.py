"""PowerPoint document parser for .pptx and .ppt files."""

import logging
import base64
import re
import string
import zipfile
from importlib import import_module
from io import BytesIO
from typing import Any, List, Tuple

from src.reinvention_ai_enterprise_memory.core.parsers.base_parser import BaseDocumentParser

logger = logging.getLogger(__name__)


class PowerPointDocumentParser(BaseDocumentParser):
    """
    Document parser for PowerPoint files (.pptx).
    Extracts text content from slides, notes, and supports mixed content.
    
    Features:
    - Text extraction from slides
    - Speaker notes extraction
    - Table content extraction
    - Image detection and cataloging
    - Slide structure preservation
    """
    
    # File types supported by this parser
    SUPPORTED_EXTENSIONS = {'pptx', 'ppt'}
    TEXT_SOURCE_MARKER = "[[SRC_TEXT]]"
    IMAGE_OCR_SOURCE_MARKER = "[[SRC_IMAGE_OCR]]"
    
    def __init__(self, 
                 include_notes: bool = True,
                 include_slide_numbers: bool = True,
                 extract_tables: bool = True,
                 use_image_ocr: bool = True,
                 litellm_proxy_url: str | None = None,
                 litellm_api_key: str | None = None,
                 litellm_team_id: str | None = None,
                 llm_request_timeout: int | None = None,
                 **_: Any):
        """
        Initialize PowerPoint parser.
        
        Args:
            include_notes: Include speaker notes in extraction
            include_slide_numbers: Add slide number headers
            extract_tables: Extract content from tables
            use_image_ocr: Extract text from embedded slide images using OCR
        """
        self.include_notes = include_notes
        self.include_slide_numbers = include_slide_numbers
        self.extract_tables = extract_tables
        self.use_image_ocr = use_image_ocr
        self._ocr_parser = None

        if self.use_image_ocr:
            try:
                tesseract_parser_module = import_module(
                    "src.reinvention_ai_enterprise_memory.core.parsers.tesseract_parser"
                )
                self._ocr_parser = tesseract_parser_module.TesseractDocumentParser()
            except Exception as ocr_init_error:
                logger.debug("PowerPoint image OCR unavailable: %s", ocr_init_error)
                self._ocr_parser = None
    
    def parse(self, file_bytes: bytes, filename: str, **kwargs) -> str:
        """
        Parse PowerPoint document and extract text content.
        
        Args:
            file_bytes: Raw bytes of the PowerPoint file
            filename: Original filename
            **kwargs: Additional parameters
                - include_metadata: bool (include presentation metadata)
            
        Returns:
            str: Extracted text content from all slides
            
        Raises:
            ValueError: If parsing fails or file type not supported
        """
        if not self.supports_file_type(filename):
            raise ValueError(
                f"Unsupported file type for PowerPoint parser: {filename}. "
                f"Supported: {', '.join(self.SUPPORTED_EXTENSIONS)}"
            )
        
        try:
            try:
                Presentation = import_module("pptx").Presentation
            except Exception as import_error:
                raise ValueError(
                    "python-pptx is required for PowerPoint parsing. "
                    "Install with: pip install python-pptx"
                ) from import_error


            # Legacy .ppt files are OLE compound files, not zip containers.
            # python-pptx supports only .pptx (Open XML zip format).
            if filename.lower().endswith('.ppt') and not zipfile.is_zipfile(BytesIO(file_bytes)):
                legacy_text = self._parse_legacy_ppt(file_bytes, filename)
                if legacy_text.strip():
                    logger.info(
                        "Extracted %s characters from legacy .ppt via fallback parser",
                        len(legacy_text),
                    )
                    return legacy_text
                raise ValueError(f"No text content extracted from legacy PowerPoint: {filename}")

            # Load modern pptx presentation from bytes
            presentation = Presentation(BytesIO(file_bytes))
            
            logger.info(f"Processing PowerPoint with {len(presentation.slides)} slides")
            
            # Extract metadata if requested
            include_metadata = kwargs.get('include_metadata', False)
            text_parts = []
            
            if include_metadata:
                metadata = self._extract_metadata(presentation)
                if metadata:
                    text_parts.append(metadata)
                    text_parts.append("")  # Blank line
            
            # Process each slide
            for slide_num, slide in enumerate(presentation.slides, start=1):
                slide_text = self._extract_slide_content(slide, slide_num)
                
                if slide_text.strip():
                    text_parts.append(slide_text)
                    text_parts.append("")  # Blank line between slides
            
            # Join all parts
            full_text = "\n".join(text_parts)
            
            if not full_text.strip():
                raise ValueError(f"No text content extracted from PowerPoint: {filename}")
            
            logger.info(
                f"Extracted {len(full_text)} characters from "
                f"{len(presentation.slides)} slides"
            )
            
            return full_text
            
        except Exception as e:
            logger.error(f"Error parsing PowerPoint document: {str(e)}", exc_info=True)
            raise ValueError(f"Error parsing PowerPoint document: {str(e)}")

    def _parse_legacy_ppt(self, file_bytes: bytes, filename: str) -> str:
        """
        Best-effort text extraction for legacy binary .ppt files.

        Strategy:
        - Extract readable UTF-16LE runs (common in OLE-backed Office docs)
        - Extract readable ASCII runs
        - De-duplicate and preserve order

        This intentionally trades formatting fidelity for broad compatibility.
        """
        text_candidates: List[str] = []

        # UTF-16LE heuristic: decode with replacement and keep readable runs.
        try:
            utf16_text = file_bytes.decode('utf-16le', errors='ignore')
            utf16_matches = re.findall(r"[\x20-\x7E\u00A0-\u024F]{4,}", utf16_text)
            text_candidates.extend(match.strip() for match in utf16_matches if match.strip())
        except Exception:
            pass

        # ASCII heuristic: extract printable runs from raw bytes.
        ascii_buffer: List[str] = []
        for byte_value in file_bytes:
            char = chr(byte_value)
            if char in string.printable and char not in {'\x0b', '\x0c'}:
                ascii_buffer.append(char)
            else:
                if len(ascii_buffer) >= 4:
                    candidate = "".join(ascii_buffer).strip()
                    if candidate:
                        text_candidates.append(candidate)
                ascii_buffer = []

        if len(ascii_buffer) >= 4:
            candidate = "".join(ascii_buffer).strip()
            if candidate:
                text_candidates.append(candidate)

        # Preserve order while removing duplicates/noisy control fragments.
        seen = set()
        cleaned_parts: List[str] = []
        for part in text_candidates:
            normalized = " ".join(part.split())
            if len(normalized) < 3:
                continue
            if normalized in seen:
                continue
            seen.add(normalized)
            cleaned_parts.append(f"{self.TEXT_SOURCE_MARKER}{normalized}")

        if not cleaned_parts:
            logger.warning("Legacy .ppt fallback produced no text for %s", filename)
            return ""

        logger.info(
            "Legacy .ppt fallback extracted %s text fragments for %s",
            len(cleaned_parts),
            filename,
        )
        return "\n\n".join(cleaned_parts)
    
    def _extract_metadata(self, presentation) -> str:
        """
        Extract presentation metadata.
        
        Args:
            presentation: pptx Presentation object
            
        Returns:
            Formatted metadata string
        """
        try:
            core_props = presentation.core_properties
            metadata_parts = ["=== Presentation Metadata ==="]
            
            if core_props.title:
                metadata_parts.append(f"Title: {core_props.title}")
            
            if core_props.author:
                metadata_parts.append(f"Author: {core_props.author}")
            
            if core_props.subject:
                metadata_parts.append(f"Subject: {core_props.subject}")
            
            if core_props.comments:
                metadata_parts.append(f"Comments: {core_props.comments}")
            
            metadata_parts.append(f"Total Slides: {len(presentation.slides)}")
            
            return "\n".join(metadata_parts)
            
        except Exception as e:
            logger.debug(f"Error extracting metadata: {e}")
            return ""
    
    def _extract_slide_content(self, slide, slide_num: int) -> str:
        """
        Extract all content from a single slide.
        
        Args:
            slide: pptx Slide object
            slide_num: Slide number (1-indexed)
            
        Returns:
            Formatted slide content
        """
        content_parts = []
        
        # Add slide header
        if self.include_slide_numbers:
            content_parts.append(f"=== Slide {slide_num} ===")
        
        # Extract text from shapes
        slide_text = self._extract_shapes_text(slide)
        if slide_text:
            content_parts.append(slide_text)
        
        # Extract speaker notes
        if self.include_notes and slide.has_notes_slide:
            notes = self._extract_notes(slide)
            if notes:
                content_parts.append(f"\n[Speaker Notes]")
                content_parts.append(f"{self.TEXT_SOURCE_MARKER}{notes}")
        
        return "\n".join(content_parts)
    
    def _extract_shapes_text(self, slide) -> str:
        """
        Extract text from all shapes in a slide.
        
        Args:
            slide: pptx Slide object
            
        Returns:
            Extracted text from all shapes
        """
        text_parts = []
        
        for shape in slide.shapes:
            text_parts.extend(self._extract_shape_contents(shape))
        
        return "\n\n".join(text_parts)

    def _extract_shape_contents(self, shape: Any) -> List[str]:
        parts: List[str] = []

        try:
            text_value = (shape.text or "").strip()
            if text_value:
                parts.append(f"{self.TEXT_SOURCE_MARKER}{text_value}")
        except Exception:
            # Some pptx shape types do not expose text safely.
            pass

        if self.extract_tables:
            try:
                has_table = bool(getattr(shape, "has_table", False))
            except Exception:
                has_table = False

            if has_table:
                table_text = self._extract_table_text(shape.table)
                if table_text:
                    parts.append(f"{self.TEXT_SOURCE_MARKER}{table_text}")

        if self.use_image_ocr and self._ocr_parser:
            has_image = False
            try:
                _ = shape.image
                has_image = True
            except Exception:
                has_image = False

            if has_image:
                image_source, image_text = self._extract_image_text_from_shape(shape)
                if image_text:
                    parts.append(f"{self.IMAGE_OCR_SOURCE_MARKER}{image_text}")

        if hasattr(shape, "shapes"):
            for sub_shape in shape.shapes:
                parts.extend(self._extract_shape_contents(sub_shape))

        return parts

    def _extract_image_text_from_shape(self, shape: Any) -> tuple[str, str]:
        ocr_parser = self._ocr_parser

        try:
            image_blob = shape.image.blob
            image_ext = getattr(shape.image, "ext", "png") or "png"

            if self.use_image_ocr and ocr_parser is not None:
                ocr_text = ocr_parser.parse(
                    image_blob,
                    f"slide_image.{image_ext}",
                ).strip()
                if ocr_text:
                    return "ocr", ocr_text

            return "", ""
        except Exception as image_ocr_error:
            logger.debug("PowerPoint image OCR failed: %s", image_ocr_error)
            return "", ""

    @staticmethod
    def _detect_image_format(image_bytes: bytes) -> str:
        if image_bytes.startswith(b'\xff\xd8\xff'):
            return 'jpeg'
        if image_bytes.startswith(b'\x89PNG'):
            return 'png'
        if image_bytes.startswith(b'GIF8'):
            return 'gif'
        if image_bytes.startswith(b'RIFF') and b'WEBP' in image_bytes[:12]:
            return 'webp'
        if image_bytes.startswith(b'II*\x00') or image_bytes.startswith(b'MM\x00*'):
            return 'tiff'
        return 'jpeg'

    @staticmethod
    def _to_image_data_url(image_bytes: bytes, image_format: str) -> str:
        base64_image = base64.b64encode(image_bytes).decode('utf-8')
        return f"data:image/{image_format};base64,{base64_image}"
    
    def _extract_table_text(self, table) -> str:
        """
        Extract text from a table structure.
        
        Args:
            table: pptx Table object
            
        Returns:
            Formatted table text
        """
        try:
            table_parts = ["[Table]"]
            
            for row in table.rows:
                row_cells = []
                for cell in row.cells:
                    cell_text = cell.text.strip() if cell.text else ""
                    row_cells.append(cell_text)
                
                # Join cells with tab separator
                row_text = " | ".join(row_cells)
                if row_text.strip():
                    table_parts.append(row_text)
            
            return "\n".join(table_parts)
            
        except Exception as e:
            logger.debug(f"Error extracting table: {e}")
            return ""
    
    def _extract_notes(self, slide) -> str:
        """
        Extract speaker notes from a slide.
        
        Args:
            slide: pptx Slide object
            
        Returns:
            Speaker notes text
        """
        try:
            notes_slide = slide.notes_slide
            text_frame = notes_slide.notes_text_frame
            
            if text_frame and text_frame.text:
                return text_frame.text.strip()
            
            return ""
            
        except Exception as e:
            logger.debug(f"Error extracting notes: {e}")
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
    
    def extract_images_metadata(self, file_bytes: bytes) -> List[Tuple[str, int]]:
        """
        Extract metadata about images in the presentation.
        
        Args:
            file_bytes: PowerPoint file bytes
            
        Returns:
            List of (image_name, slide_number) tuples
        """
        try:
            try:
                Presentation = import_module("pptx").Presentation
            except Exception as import_error:
                raise ValueError(
                    "python-pptx is required for PowerPoint parsing. "
                    "Install with: pip install python-pptx"
                ) from import_error

            presentation = Presentation(BytesIO(file_bytes))
            images = []
            
            for slide_num, slide in enumerate(presentation.slides, start=1):
                for shape in slide.shapes:
                    try:
                        image_obj = shape.image
                        image_name = getattr(image_obj, 'filename', f'image_{slide_num}')
                        images.append((image_name, slide_num))
                    except Exception:
                        continue
            
            return images
            
        except Exception as e:
            logger.error(f"Error extracting image metadata: {e}")
            return []
