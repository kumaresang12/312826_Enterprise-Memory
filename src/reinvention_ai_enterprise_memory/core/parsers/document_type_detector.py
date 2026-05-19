"""Document Type Detector - Intelligently identifies document types and content."""

import logging
from typing import Dict, Tuple, Optional
from enum import Enum

logger = logging.getLogger(__name__)


class DocumentType(Enum):
    """Document type classifications."""
    PDF_TEXT = "pdf_text"
    PDF_SCANNED = "pdf_scanned"
    PDF_MIXED = "pdf_mixed"
    DOCX = "docx"
    DOC = "doc"
    XLSX = "xlsx"
    XLS = "xls"
    CSV = "csv"
    PPTX = "pptx"
    PPT = "ppt"
    HTML = "html"
    IMAGE = "image"
    TEXT = "text"
    BPMN = "bpmn"
    UNKNOWN = "unknown"


class ContentFormat(Enum):
    """Content format within documents."""
    TEXT_ONLY = "text_only"
    IMAGE_ONLY = "image_only"
    MIXED_CONTENT = "mixed_content"
    STRUCTURED_DATA = "structured_data"


class DocumentTypeDetector:
    """
    Intelligently detects document types and recommends appropriate parsers.
    
    Supports:
    - Text-based documents (PDF, DOCX, PPT, HTML)
    - Mixed-content documents (text + embedded images)
    - Scanned PDFs
    - Image-only files (JPEG, PNG, TIFF)
    - Screenshots, diagrams, tables captured as images
    """
    
    # File type to document type mapping
    EXTENSION_MAP = {
        # PDF types
        'pdf': DocumentType.PDF_TEXT,
        
        # Word documents
        'docx': DocumentType.DOCX,
        'doc': DocumentType.DOC,
        
        # Excel spreadsheets
        'xlsx': DocumentType.XLSX,
        'xls': DocumentType.XLS,
        'xlsm': DocumentType.XLSX,
        'xlsb': DocumentType.XLSX,
        'csv': DocumentType.CSV,
        
        # PowerPoint presentations
        'pptx': DocumentType.PPTX,
        'ppt': DocumentType.PPT,
        
        # Web documents
        'html': DocumentType.HTML,
        'htm': DocumentType.HTML,
        
        # Business process diagrams
        'bpmn': DocumentType.BPMN,
        
        # Images
        'png': DocumentType.IMAGE,
        'jpg': DocumentType.IMAGE,
        'jpeg': DocumentType.IMAGE,
        'tiff': DocumentType.IMAGE,
        'tif': DocumentType.IMAGE,
        'bmp': DocumentType.IMAGE,
        'gif': DocumentType.IMAGE,
        'webp': DocumentType.IMAGE,
        
        # Text files
        'txt': DocumentType.TEXT,
    }
    
    # Magic bytes for file type detection
    MAGIC_BYTES = {
        b'%PDF-': DocumentType.PDF_TEXT,
        b'PK\x03\x04': None,  # ZIP-based (DOCX, XLSX, PPTX) - need further inspection
        b'\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1': None, #for .ppt, .doc and .xls files - need further inspection
        b'\x89PNG': DocumentType.IMAGE,
        b'\xff\xd8\xff': DocumentType.IMAGE,  # JPEG
        b'II*\x00': DocumentType.IMAGE,  # TIFF (little-endian)
        b'MM\x00*': DocumentType.IMAGE,  # TIFF (big-endian)
        b'GIF89a': DocumentType.IMAGE,
        b'GIF87a': DocumentType.IMAGE,
        b'BM': DocumentType.IMAGE,  # BMP
        b'RIFF': DocumentType.IMAGE,  # WEBP (if followed by WEBP string)
        b'<!DOCTYPE html': DocumentType.HTML,
        b'<html': DocumentType.HTML,
    }
    
    @classmethod
    def detect_document_type(
        cls, 
        file_bytes: bytes, 
        filename: str
    ) -> Tuple[DocumentType, ContentFormat]:
        """
        Detect document type and content format.
        
        Args:
            file_bytes: Raw bytes of the document
            filename: Original filename
            
        Returns:
            Tuple of (DocumentType, ContentFormat)
        """
        # First, try extension-based detection
        extension = cls._get_extension(filename)
        doc_type = cls.EXTENSION_MAP.get(extension, DocumentType.UNKNOWN)
        type_conflict=False
        
        # Validate with magic bytes
        magic_type = cls._detect_from_magic_bytes(file_bytes)
        if magic_type and magic_type != doc_type:
            logger.warning(
                f"Extension mismatch: {filename} extension suggests {doc_type}, "
                f"but magic bytes suggest {magic_type}. Using magic bytes."
            )
            type_conflict=True
        
        # Detect content format
        if type_conflict:
            content_format=[]
            content_format.append(cls._detect_content_format(file_bytes, magic_type))
            content_format.append(cls._detect_content_format(file_bytes, doc_type))
        else:
            content_format = cls._detect_content_format(file_bytes, doc_type)
        
        # Refine PDF type (text, scanned, or mixed)
        if doc_type == DocumentType.PDF_TEXT:
            doc_type = cls._refine_pdf_type(file_bytes)
        
        logger.info(
            f"Detected document type: {doc_type.value}, "
            f"content format: {content_format.value if not type_conflict else [cf.value for cf in content_format]} for {filename}"
        )
        if type_conflict:
            return [magic_type, doc_type], content_format
        return doc_type, content_format
    
    @classmethod
    def _get_extension(cls, filename: str) -> str:
        """Extract file extension from filename."""
        if '.' in filename:
            return filename.rsplit('.', 1)[1].lower()
        return ''
    
    @classmethod
    def _detect_from_magic_bytes(cls, file_bytes: bytes) -> Optional[DocumentType]:
        """Detect file type from magic bytes."""
        if not file_bytes:
            return None
        
        # Check magic bytes
        for magic, doc_type in cls.MAGIC_BYTES.items():
            if file_bytes.startswith(magic):
                # Special handling for ZIP-based formats
                if magic == b'PK\x03\x04':
                    return cls._detect_zip_based_format(file_bytes)
                if magic == b'\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1':
                    return cls._old_microsoft_file_formats(file_bytes)
                return doc_type
        
        return None
    
    @classmethod
    def _detect_zip_based_format(cls, file_bytes: bytes) -> Optional[DocumentType]:
        """
        Detect specific ZIP-based format (DOCX, XLSX, PPTX).
        These all use the same ZIP container format.
        """
        try:
            import zipfile
            from io import BytesIO
            
            with zipfile.ZipFile(BytesIO(file_bytes)) as zf:
                namelist = zf.namelist()
                
                # Check for DOCX
                if 'word/document.xml' in namelist:
                    return DocumentType.DOCX
                
                # Check for XLSX
                if 'xl/workbook.xml' in namelist:
                    return DocumentType.XLSX
                
                # Check for PPTX
                if 'ppt/presentation.xml' in namelist:
                    return DocumentType.PPTX
                
        except Exception as e:
            logger.debug(f"Error detecting ZIP-based format: {e}")
        
        return None
    @classmethod
    def _old_microsoft_file_formats(cls, file_bytes: bytes) -> Optional[DocumentType]:
        """
        Detect specific old Microsoft file formats (DOC, XLS, PPT).
        These all use the same OLE Compound File format.
        """
        try:
            import olefile
            from io import BytesIO
            
            with olefile.OleFileIO(BytesIO(file_bytes)) as ole:
                if ole.exists('WordDocument'):
                    return DocumentType.DOC
                if ole.exists('Workbook'):
                    return DocumentType.XLS
                if ole.exists('PowerPoint Document'):
                    return DocumentType.PPT
            return None   
        except Exception as e:
            logger.debug(f"Error detecting old Microsoft file formats: {e}")
            return None
                
    @classmethod
    def _detect_content_format(
        cls, 
        file_bytes: bytes, 
        doc_type: DocumentType
    ) -> ContentFormat:
        """
        Detect content format (text-only, image-only, mixed).
        """
        # Images are always image-only
        if doc_type == DocumentType.IMAGE:
            return ContentFormat.IMAGE_ONLY
        
        # Spreadsheets are structured data
        if doc_type in (DocumentType.XLSX, DocumentType.XLS, DocumentType.CSV):
            return ContentFormat.STRUCTURED_DATA
        
        # For other formats, we'll detect during parsing
        # Default to mixed content for safety (enables all extraction methods)
        if doc_type in (DocumentType.PDF_TEXT, DocumentType.DOCX, DocumentType.PPTX, DocumentType.PPT):
            return ContentFormat.MIXED_CONTENT
        
        # Text files are text-only
        if doc_type in (DocumentType.TEXT, DocumentType.HTML):
            return ContentFormat.TEXT_ONLY
        
        return ContentFormat.TEXT_ONLY
    
    @classmethod
    def _refine_pdf_type(cls, file_bytes: bytes) -> DocumentType:
        """
        Refine PDF type: determine if it's text-based, scanned, or mixed.
        
        Uses heuristics:
        - Text-based: Contains extractable text
        - Scanned: Contains images but little/no extractable text
        - Mixed: Contains both images and text
        """
        try:
            import fitz  # PyMuPDF
            from io import BytesIO
            
            doc = fitz.open(stream=file_bytes, filetype='pdf')
            
            total_text_length = 0
            total_images = 0
            pages_checked = 0
            max_pages_to_check = min(5, len(doc))  # Check first 5 pages
            
            for page_num in range(max_pages_to_check):
                page = doc[page_num]
                
                # Get text length
                text = page.get_text()
                if text:
                    total_text_length += len(str(text).strip())
                
                # Get image count
                images = page.get_images()
                total_images += len(images)
                
                pages_checked += 1
            
            doc.close()
            
            # Heuristics for classification
            avg_text_per_page = total_text_length / pages_checked if pages_checked > 0 else 0
            avg_images_per_page = total_images / pages_checked if pages_checked > 0 else 0
            
            # Scanned: very little text, multiple images
            if avg_text_per_page < 50 and avg_images_per_page >= 0.5:
                return DocumentType.PDF_SCANNED
            
            # Mixed: both text and images
            elif avg_text_per_page > 50 and avg_images_per_page >= 0.3:
                return DocumentType.PDF_MIXED
            
            # Text-based: mostly text
            else:
                return DocumentType.PDF_TEXT
                
        except Exception as e:
            logger.debug(f"Error refining PDF type: {e}")
            return DocumentType.PDF_TEXT  # Default to text-based
    
    @classmethod
    def recommend_parser_strategy(
        cls, 
        doc_type: DocumentType, 
        content_format: ContentFormat
    ) -> str:
        """
        Recommend the best parser strategy for a given document type.
        
        Args:
            doc_type: The detected document type
            content_format: The detected content format
            
        Returns:
            Parser strategy name
        """
        # Image files should use image parser (which can route OCR vs LLM)
        if doc_type == DocumentType.IMAGE:
            return 'image'
        
        # Scanned PDFs need OCR
        if doc_type == DocumentType.PDF_SCANNED:
            return 'ocr'
        
        # Mixed content DOCX should use multimodal extraction
        if doc_type == DocumentType.DOCX and content_format == ContentFormat.MIXED_CONTENT:
            return 'multimodal'

        # PowerPoint files
        if doc_type in (DocumentType.PPTX, DocumentType.PPT):
            return 'powerpoint'
        
        # HTML files
        if doc_type == DocumentType.HTML:
            return 'html'
        
        # BPMN process diagrams
        if doc_type == DocumentType.BPMN:
            return 'bpmn'
        
        # Excel and CSV files
        if doc_type in (DocumentType.XLSX, DocumentType.XLS, DocumentType.CSV):
            return 'excel'
        
        # Mixed content PDFs - use multimodal parser
        if doc_type == DocumentType.PDF_MIXED:
            return 'multimodal'
        
        # Word documents with potential images
        if doc_type == DocumentType.DOCX and content_format == ContentFormat.MIXED_CONTENT:
            return 'multimodal'
        
        # Default to fitz for general documents
        return 'fitz'
    
    @classmethod
    def get_supported_formats(cls) -> Dict[str, list]:
        """
        Get list of all supported formats grouped by category.
        
        Returns:
            Dictionary mapping categories to supported extensions
        """
        return {
            'text_documents': ['pdf', 'docx', 'doc', 'txt', 'html', 'htm', 'bpmn'],
            'presentations': ['pptx', 'ppt'],
            'spreadsheets': ['xlsx', 'xls', 'xlsm', 'xlsb', 'csv'],
            'images': ['png', 'jpg', 'jpeg', 'tiff', 'tif', 'bmp', 'gif', 'webp'],
            'scanned_documents': ['pdf (scanned)', 'tiff', 'tif'],
        }
