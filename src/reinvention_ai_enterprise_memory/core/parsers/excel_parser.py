"""Excel and CSV document parser for .xlsx, .xls, and .csv files."""
import csv
from openpyxl import load_workbook
from io import BytesIO, StringIO
from src.reinvention_ai_enterprise_memory.core.parsers.base_parser import BaseDocumentParser


class ExcelDocumentParser(BaseDocumentParser):
    """
    Document parser for Excel and CSV files (.xlsx, .xls, .csv).
    Extracts text content from all sheets and cells.
    """
    
    # File types supported by this parser
    SUPPORTED_EXTENSIONS = {'xlsx', 'xls', 'xlsm', 'xlsb', 'csv'}
    
    @staticmethod
    def _is_zip_container(file_bytes: bytes) -> bool:
        """Return True when bytes indicate a ZIP/OpenXML workbook container."""
        return file_bytes.startswith(b"PK\x03\x04")
    
    def parse(self, file_bytes: bytes, filename: str, **kwargs) -> str:
        """
        Parse Excel or CSV document and extract text content.
        
        Args:
            file_bytes: Raw bytes of the Excel or CSV file
            filename: Original filename
            **kwargs: Additional parameters (not used for Excel/CSV)
            
        Returns:
            str: Extracted text content from all sheets/rows
            
        Raises:
            ValueError: If parsing fails or file type not supported
        """
        if not self.supports_file_type(filename):
            raise ValueError(
                f"Unsupported file type for ExcelParser: {filename}. "
                f"Supported: {', '.join(self.SUPPORTED_EXTENSIONS)}"
            )
        
        # Check if file is CSV
        file_extension = self.get_file_extension(filename)
        if file_extension == 'csv':
            return self._parse_csv(file_bytes, filename)
        
        try:
            if self._is_zip_container(file_bytes):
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
            elif file_extension == 'xls':
                full_text = self._parse_legacy_xls(file_bytes, filename)
            else:
                raise ValueError(
                    f"Unsupported non-OpenXML Excel format for file: {filename}"
                )
            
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
    
    def _parse_csv(self, file_bytes: bytes, filename: str) -> str:
        """
        Parse CSV file and extract text content.
        
        Args:
            file_bytes: Raw bytes of the CSV file
            filename: Original filename
            
        Returns:
            str: Extracted text content formatted as tab-separated values
            
        Raises:
            ValueError: If parsing fails
        """
        try:
            # Decode bytes to string
            text_content = file_bytes.decode('utf-8')
            
            # Parse CSV
            csv_reader = csv.reader(StringIO(text_content))
            
            # Extract all rows
            text_parts = []
            for row in csv_reader:
                # Filter out empty values and join with tab separator
                row_text = "\t".join(str(cell).strip() for cell in row if cell)
                if row_text:  # Only add non-empty rows
                    text_parts.append(row_text)
            
            if not text_parts:
                raise ValueError(f"No text content extracted from CSV file: {filename}")
            
            # Join all rows with newline
            return "\n".join(text_parts)
            
        except UnicodeDecodeError:
            # Try with different encodings if UTF-8 fails
            try:
                text_content = file_bytes.decode('latin-1')
                csv_reader = csv.reader(StringIO(text_content))
                
                text_parts = []
                for row in csv_reader:
                    row_text = "\t".join(str(cell).strip() for cell in row if cell)
                    if row_text:
                        text_parts.append(row_text)
                
                if not text_parts:
                    raise ValueError(f"No text content extracted from CSV file: {filename}")
                
                return "\n".join(text_parts)
            except Exception as e:
                raise ValueError(f"Error parsing CSV with different encoding: {str(e)}")
        except Exception as e:
            raise ValueError(f"Error parsing CSV document: {str(e)}")
    def _parse_legacy_xls(self, file_bytes: bytes, filename: str) -> str:
        """
        Parse legacy XLS file using olefile and extract text content.
        """
        import xlrd
        book=xlrd.open_workbook(file_contents=file_bytes)
        text_parts = []
        for sheet in book.sheets():
            text_parts.append(f"=== Sheet: {sheet.name} ===")
            sheet_text = []
            for row_idx in range(sheet.nrows):
                row_values = [
                    str(sheet.cell_value(row_idx, col_idx)).strip()
                    for col_idx in range(sheet.ncols)
                ]
                row_text = "\t".join(row_values).strip()
                if row_text:
                    sheet_text.append(row_text)
            if sheet_text:
                text_parts.append("\n".join(sheet_text))
            text_parts.append("")
        if hasattr(book, 'release_resources'):
            book.release_resources()
        full_text="\n\n".join(text_parts).strip()
        if not full_text:
            raise ValueError(f"No text content extracted from legacy XLS file: {filename}")
        return full_text

