"""Excel document parser for .xlsx and .xls files."""

from openpyxl import load_workbook
from io import BytesIO
from src.reinvention_ai_enterprise_memory.core.parsers.base_parser import BaseDocumentParser


class ExcelDocumentParser(BaseDocumentParser):
    """
    Document parser for Excel files (.xlsx, .xls).
    Extracts text content from all sheets and cells.
    """
    
    # File types supported by this parser
    SUPPORTED_EXTENSIONS = {'xlsx', 'xls', 'xlsm', 'xlsb'}
    
    def parse(self, file_bytes: bytes, filename: str, **kwargs) -> str:
        """
        Parse Excel document and extract text content.
        
        Args:
            file_bytes: Raw bytes of the Excel file
            filename: Original filename
            **kwargs: Additional parameters (not used for Excel)
            
        Returns:
            str: Extracted text content from all sheets
            
        Raises:
            ValueError: If parsing fails or file type not supported
        """
        if not self.supports_file_type(filename):
            raise ValueError(
                f"Unsupported file type for ExcelParser: {filename}. "
                f"Supported: {', '.join(self.SUPPORTED_EXTENSIONS)}"
            )
        
        try:
            # Load workbook from bytes
            workbook = load_workbook(BytesIO(file_bytes), data_only=True)
            
            # Extract text from all sheets
            text_parts = []
            
            for sheet_name in workbook.sheetnames:
                sheet = workbook[sheet_name]
                
                # Add sheet name as header
                text_parts.append(f"=== Sheet: {sheet_name} ===")
                
                # Extract all cell values
                sheet_text = []
                for row in sheet.iter_rows(values_only=True):
                    # Filter out None values and convert to strings
                    row_values = [
                        str(cell) if cell is not None else ""
                        for cell in row
                    ]
                    # Join row values with tab separator
                    row_text = "\t".join(row_values).strip()
                    if row_text:  # Only add non-empty rows
                        sheet_text.append(row_text)
                
                # Add sheet content
                if sheet_text:
                    text_parts.append("\n".join(sheet_text))
                
                # Add blank line between sheets
                text_parts.append("")
            
            # Close workbook
            workbook.close()
            
            # Join all sheets with double newline
            full_text = "\n\n".join(text_parts)
            
            if not full_text.strip():
                raise ValueError(f"No text content extracted from Excel file: {filename}")
            
            return full_text
            
        except Exception as e:
            raise ValueError(f"Error parsing Excel document: {str(e)}")
    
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
