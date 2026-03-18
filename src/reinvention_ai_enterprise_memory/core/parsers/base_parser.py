"""Base abstract class for document parsers."""

from abc import ABC, abstractmethod


class BaseDocumentParser(ABC):
    """
    Abstract base class for document parsers.
    All parser implementations must inherit from this class.
    """
    
    @abstractmethod
    def parse(self, file_bytes: bytes, filename: str, **kwargs) -> str:
        """
        Parse document from bytes and extract text content.
        
        Args:
            file_bytes: Raw bytes of the document
            filename: Original filename (used to determine file type)
            **kwargs: Additional parser-specific parameters
            
        Returns:
            str: Extracted text content from the document
            
        Raises:
            ValueError: If parsing fails or file type not supported
        """
        pass
    
    @abstractmethod
    def supports_file_type(self, filename: str) -> bool:
        """
        Check if this parser supports the given file type.
        
        Args:
            filename: Name of the file to check
            
        Returns:
            bool: True if this parser can handle the file type
        """
        pass
    
    def get_file_extension(self, filename: str) -> str:
        """
        Extract file extension from filename.
        
        Args:
            filename: Name of the file
            
        Returns:
            str: Lowercase file extension without dot (e.g., 'pdf', 'docx')
        """
        return filename.lower().split('.')[-1] if '.' in filename else ''
