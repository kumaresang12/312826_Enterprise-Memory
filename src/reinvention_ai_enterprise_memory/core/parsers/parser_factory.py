"""Factory for creating document parser instances."""

from typing import Dict, Type
from src.reinvention_ai_enterprise_memory.core.parsers.base_parser import BaseDocumentParser
from src.reinvention_ai_enterprise_memory.core.parsers.fitz_parser import FitzDocumentParser
from src.reinvention_ai_enterprise_memory.core.parsers.tesseract_parser import TesseractDocumentParser
from src.reinvention_ai_enterprise_memory.core.parsers.excel_parser import ExcelDocumentParser
from src.reinvention_ai_enterprise_memory.core.parsers.powerpoint_parser import PowerPointDocumentParser
from src.reinvention_ai_enterprise_memory.core.parsers.html_parser import HTMLDocumentParser
from src.reinvention_ai_enterprise_memory.core.parsers.image_vision_parser import ImageVisionParser
from src.reinvention_ai_enterprise_memory.core.parsers.bpmn_parser import BPMNDocumentParser
from src.reinvention_ai_enterprise_memory.core.parsers.docling_parser import DoclingDocumentParser
from src.reinvention_ai_enterprise_memory.core.parsers.markitdown_parser import MarkItDownDocumentParser


class DocumentParserFactory:
    """
    Factory for creating document parser instances based on strategy.
    """
    
    # Registry of available parsers
    _parsers: Dict[str, Type[BaseDocumentParser]] = {
        'fitz': FitzDocumentParser,
        'tesseract': TesseractDocumentParser,
        'excel': ExcelDocumentParser,
        'powerpoint': PowerPointDocumentParser,
        'html': HTMLDocumentParser,
        'image': ImageVisionParser,
        'bpmn': BPMNDocumentParser,
        'docling': DoclingDocumentParser,
        'markitdown': MarkItDownDocumentParser,
    }

    # File extension to preferred parser strategy mapping
    _extension_strategy_map: Dict[str, str] = {
        'pdf': 'fitz',
        'docx': 'fitz',
        'doc': 'fitz',
        'txt': 'fitz',
        'xps': 'fitz',
        'epub': 'fitz',
        'mobi': 'fitz',
        'fb2': 'fitz',
        'cbz': 'fitz',
        'svg': 'fitz',
        'xlsx': 'excel',
        'xls': 'excel',
        'xlsm': 'excel',
        'csv': 'excel',
        'pptx': 'powerpoint',
        'ppt': 'powerpoint',
        'html': 'html',
        'htm': 'html',
        'bpmn': 'bpmn',
        'png': 'image',
        'jpg': 'image',
        'jpeg': 'image',
        'tiff': 'tesseract',
        'tif': 'tesseract',
        'bmp': 'image',
        'gif': 'image',
        'webp': 'image',
    }
    
    @classmethod
    def create_parser(cls, strategy: str = 'fitz', **kwargs) -> BaseDocumentParser:
        """
        Create a document parser instance based on strategy.
        
        Args:
            strategy: Parser strategy name ('fitz', 'tesseract')
            **kwargs: Strategy-specific initialization parameters
            
        Returns:
            BaseDocumentParser: Instance of the requested parser
            
        Raises:
            ValueError: If strategy is not supported
            
        Examples:
            >>> # Default fitz parser for PDF/Word
            >>> parser = DocumentParserFactory.create_parser('fitz')
            
            >>> # Tesseract for OCR (future)
            >>> parser = DocumentParserFactory.create_parser('tesseract', language='eng')
        """
        if strategy not in cls._parsers:
            raise ValueError(
                f"Unknown parser strategy: '{strategy}'. "
                f"Available strategies: {', '.join(cls._parsers.keys())}"
            )
        
        parser_class = cls._parsers[strategy]
        return parser_class(**kwargs)
    
    @classmethod
    def register_parser(cls, name: str, parser_class: Type[BaseDocumentParser]):
        """
        Register a new parser strategy.
        
        Args:
            name: Strategy name
            parser_class: Parser class (must inherit from BaseDocumentParser)
            
        Example:
            >>> class CustomParser(BaseDocumentParser):
            ...     def parse(self, file_bytes, filename, **kwargs):
            ...         # Custom implementation
            ...         pass
            >>> DocumentParserFactory.register_parser('custom', CustomParser)
        """
        if not issubclass(parser_class, BaseDocumentParser):
            raise TypeError(
                f"Parser class must inherit from BaseDocumentParser, "
                f"got {parser_class.__name__}"
            )
        cls._parsers[name] = parser_class
    
    @classmethod
    def get_available_strategies(cls) -> list:
        """
        Get list of available parser strategies.
        
        Returns:
            list: List of strategy names
        """
        return list(cls._parsers.keys())
    
    @classmethod
    def get_parser_for_file(
        cls,
        filename: str,
        preferred_strategy: str = 'fitz',
        **kwargs,
    ) -> BaseDocumentParser:
        """
        Get appropriate parser for a file based on its extension.
        Falls back to preferred strategy if no specific match.
        
        Args:
            filename: Name of the file to parse
            preferred_strategy: Preferred strategy if multiple parsers support the file
            
        Returns:
            BaseDocumentParser: Parser instance that supports the file type
            
        Raises:
            ValueError: If no parser supports the file type
        """
        extension = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''
        mapped_strategy = cls._extension_strategy_map.get(extension)

        # Try extension-mapped strategy first
        if mapped_strategy and mapped_strategy in cls._parsers:
            parser = cls.create_parser(mapped_strategy, **kwargs)
            if parser.supports_file_type(filename):
                return parser

        # Then try preferred strategy
        if preferred_strategy in cls._parsers:
            parser = cls.create_parser(preferred_strategy, **kwargs)
            if parser.supports_file_type(filename):
                return parser
        
        # Try all other parsers
        for strategy in cls._parsers:
            if strategy != preferred_strategy:
                parser = cls.create_parser(strategy, **kwargs)
                if parser.supports_file_type(filename):
                    return parser
        
        raise ValueError(
            f"No parser supports file type: {filename}. "
            f"Available strategies: {', '.join(cls.get_available_strategies())}"
        )
