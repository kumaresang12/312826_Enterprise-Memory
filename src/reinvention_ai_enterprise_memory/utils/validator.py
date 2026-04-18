"""
Input validation utilities for security and data integrity
Implements validation rules from Secure Vibe Coding Guidelines
"""

import os
import re

from fastapi import HTTPException


class InputValidator:
    """Centralized input validation for all parameters"""

    # Regex patterns
    ALPHANUMERIC_PATTERN = r"^[a-zA-Z0-9_-]+$"
    UUID_PATTERN = r"^[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}$"
    LANGUAGE_CODE_PATTERN = r"^[A-Za-z]{2}$"
    IDENTIFIER_PATTERN = r"^[a-zA-Z0-9_.-]+$"

    # Allowed values
    VALID_LANGUAGE_CODES = [
        "en",
        "fr",
        "es",
        "de",
        "zh",
        "ja",
        "ko",
        "it",
        "pt",
        "ru",
        "ar",
        "hi",
        "bn",
    ]
    VALID_CLASSIFICATION_CONTEXTS = [
        "sop",
        "rfp",
        "policy",
        "contract",
        "manual",
        "procedure",
        "guidelines",
        "report",
        "method1",
        "arc"
    ]

    # SQL injection patterns to block
    SQL_INJECTION_PATTERNS = [
        r"(\bOR\b|\bAND\b).*[=<>]",
        r"(;|--|\|\||\/\*|\*\/)",
        r"(\bDROP\b|\bDELETE\b|\bUPDATE\b|\bINSERT\b|\bEXEC\b|\bUNION\b)",
        r"(xp_|sp_|0x[0-9a-f]+)",
    ]

    # File validation configuration
    ALLOWED_FILE_EXTENSIONS = {
        ".pdf",
        ".docx",
        ".doc",
        ".pptx",
        ".ppt",
        ".xlsx",
        ".xls",
        ".xlsm",
        ".txt",
        ".csv",
        ".html",
        ".htm",
        ".jpeg",
        ".jpg",
        ".png",
        ".tiff",
        ".tif",
        ".bmp",
        ".gif",
        ".webp",
        ".bpmn",
    }
    ZIP_CONTENT_TYPES = {
        "application/zip",
        "application/x-zip-compressed",
        "multipart/x-zip",
    }

    FILE_MAX_SIZE_BYTES = int(os.getenv("FILE_MAX_SIZE_MB", "100")) * 1024 * 1024
    ZIP_MAX_ENTRIES = int(os.getenv("ZIP_MAX_ENTRIES", "200"))
    ZIP_MAX_TOTAL_UNCOMPRESSED_BYTES = int(os.getenv("ZIP_MAX_TOTAL_UNCOMPRESSED_MB", "300")) * 1024 * 1024
    ZIP_MAX_COMPRESSION_RATIO = float(os.getenv("ZIP_MAX_COMPRESSION_RATIO", "100.0"))
    MAX_FILES_PER_REQUEST = int(os.getenv("MAX_FILES_PER_REQUEST", "10"))
    ZIP_MAX_EXTRACTED_FILES_PER_REQUEST = int(os.getenv("ZIP_MAX_EXTRACTED_FILES_PER_REQUEST", "10"))
    ZIP_MAX_UPLOADS_PER_REQUEST = int(os.getenv("ZIP_MAX_UPLOADS_PER_REQUEST", "10"))

    @staticmethod
    def validate_tenant_id(tenant_id: str) -> str:
        """
        Validate tenant identifier

        Args:
            tenant_id: Tenant identifier to validate

        Returns:
            Validated tenant_id

        Raises:
            HTTPException: If validation fails
        """
        if not tenant_id or not tenant_id.strip():
            raise HTTPException(status_code=400, detail="tenant-id is required and cannot be empty")

        tenant_id = tenant_id.strip()

        if len(tenant_id) < 1 or len(tenant_id) > 50:
            raise HTTPException(
                status_code=400, detail="tenant-id must be between 1 and 50 characters"
            )

        if not re.match(InputValidator.ALPHANUMERIC_PATTERN, tenant_id):
            raise HTTPException(
                status_code=400,
                detail="tenant-id can only contain alphanumeric characters, hyphens, and underscores",
            )

        # Check for SQL injection patterns
        InputValidator._check_sql_injection(tenant_id, "tenant-id")

        return tenant_id

    @staticmethod
    def validate_classification_context(classification_context: str) -> str:
        """
        Validate classification context

        Args:
            classification_context: Classification context to validate

        Returns:
            Validated classification_context

        Raises:
            HTTPException: If validation fails
        """
        if not classification_context or not classification_context.strip():
            raise HTTPException(status_code=400, detail="classification-context is required")

        classification_context = classification_context.strip()

        if len(classification_context) < 2 or len(classification_context) > 50:
            raise HTTPException(
                status_code=400, detail="classification-context must be between 2 and 50 characters"
            )

        if not re.match(r"^[A-Za-z0-9]+$", classification_context):
            raise HTTPException(
                status_code=400,
                detail="classification-context can only contain alphanumeric characters",
            )

        if classification_context not in InputValidator.VALID_CLASSIFICATION_CONTEXTS:
            raise HTTPException(
                status_code=400,
                detail=f"classification-context '{classification_context}' not supported. Valid contexts: {', '.join(InputValidator.VALID_CLASSIFICATION_CONTEXTS)}",
            )

        InputValidator._check_sql_injection(classification_context, "classification-context")

        return classification_context

    @staticmethod
    def validate_language(language: str) -> str:
        """
        Validate language code (ISO 639-1)

        Args:
            language: Language code to validate

        Returns:
            Validated language code (lowercase)

        Raises:
            HTTPException: If validation fails
        """
        if not language or not language.strip():
            raise HTTPException(status_code=400, detail="language is required")

        language = language.strip().lower()

        if not re.match(InputValidator.LANGUAGE_CODE_PATTERN, language):
            raise HTTPException(
                status_code=400,
                detail="language must be a 2-letter ISO 639-1 code (e.g., en, fr, es)",
            )

        if language not in InputValidator.VALID_LANGUAGE_CODES:
            raise HTTPException(
                status_code=400,
                detail=f"language code '{language}' not supported. Valid codes: {', '.join(InputValidator.VALID_LANGUAGE_CODES)}",
            )

        return language

    @staticmethod
    def validate_ingestion_id(ingestion_id: str | None) -> str | None:
        """
        Validate ingestion identifier

        Args:
            ingestion_id: Ingestion ID to validate

        Returns:
            Validated ingestion_id or None

        Raises:
            HTTPException: If validation fails
        """
        if not ingestion_id:
            return None

        ingestion_id = ingestion_id.strip()

        if len(ingestion_id) != 36:
            raise HTTPException(
                status_code=400,
                detail="ingestion_id must be a valid UUID format (e.g., 123e4567-e89b-12d3-a456-426614174000)",
            )

        if not re.match(InputValidator.UUID_PATTERN, ingestion_id):
            raise HTTPException(
                status_code=400,
                detail="ingestion_id must be a valid UUID format (e.g., 123e4567-e89b-12d3-a456-426614174000)",
            )

        return ingestion_id

    @staticmethod
    def validate_version(version: int | None, allow_negative: bool = True) -> int | None:
        """
        Validate version number

        Args:
            version: Version number to validate
            allow_negative: Whether to allow -1 for 'latest' (retrieval only)

        Returns:
            Validated version

        Raises:
            HTTPException: If validation fails
        """
        if version is None:
            return None

        if allow_negative:
            if version < -1 or version > 1000:
                raise HTTPException(
                    status_code=400, detail="version must be -1 (latest) or between 0 and 1000"
                )
        elif version < 0 or version > 1000:
            raise HTTPException(status_code=400, detail="version must be between 0 and 1000")

        return version

    @staticmethod
    def validate_search_query(search_query: str) -> str:
        """
        Validate search query

        Args:
            search_query: Search query to validate

        Returns:
            Validated and sanitized search query

        Raises:
            HTTPException: If validation fails
        """
        if not search_query or not search_query.strip():
            raise HTTPException(status_code=400, detail="search_query cannot be empty")

        search_query = search_query.strip()

        if len(search_query) > 10000:
            raise HTTPException(
                status_code=400, detail="search_query cannot exceed 10000 characters"
            )

        # Remove control characters but keep printable characters and whitespace
        search_query = "".join(
            char for char in search_query if char.isprintable() or char.isspace()
        )

        # Check for SQL injection patterns
        cleaned_query = search_query.strip()
        InputValidator._check_sql_injection(cleaned_query, "search_query")

        return cleaned_query

    @staticmethod
    def validate_trace_id(trace_id: str | None) -> str | None:
        """
        Validate trace identifier

        Args:
            trace_id: Trace ID to validate

        Returns:
            Validated trace_id or None

        Raises:
            HTTPException: If validation fails
        """
        if not trace_id:
            return None

        trace_id = trace_id.strip()

        if len(trace_id) != 36:
            raise HTTPException(
                status_code=400,
                detail="trace-id must be a valid UUID format (e.g., 123e4567-e89b-12d3-a456-426614174000)",
            )

        if not re.match(InputValidator.UUID_PATTERN, trace_id):
            raise HTTPException(
                status_code=400,
                detail="trace-id must be a valid UUID format (e.g., 123e4567-e89b-12d3-a456-426614174000)",
            )

        return trace_id

    @staticmethod
    def validate_optional_identifier(value: str | None, field_name: str) -> str | None:
        """
        Validate optional identifier fields (x-transactionId, source_id)
        Must be in UUID format

        Args:
            value: Value to validate (must be UUID format)
            field_name: Name of the field (for error messages)

        Returns:
            Validated value or None

        Raises:
            HTTPException: If validation fails
        """
        if not value:
            return None

        value = value.strip()

        if len(value) != 36:
            raise HTTPException(
                status_code=400,
                detail=f"{field_name} must be a valid UUID format (e.g., 123e4567-e89b-12d3-a456-426614174000)",
            )

        if not re.match(InputValidator.UUID_PATTERN, value):
            raise HTTPException(
                status_code=400,
                detail=f"{field_name} must be a valid UUID format (e.g., 123e4567-e89b-12d3-a456-426614174000)",
            )

        return value

    @staticmethod
    def validate_source_id(source_id: str | None) -> str | None:
        """
        Validate source/use case identifier
        Allows alphanumeric characters, underscores, hyphens, and dots

        Args:
            source_id: Source identifier to validate

        Returns:
            Validated source_id or None

        Raises:
            HTTPException: If validation fails
        """
        if not source_id:
            return None

        source_id = source_id.strip()

        if len(source_id) < 1 or len(source_id) > 100:
            raise HTTPException(
                status_code=400, detail="source_id must be between 1 and 100 characters"
            )

        if not re.match(InputValidator.IDENTIFIER_PATTERN, source_id):
            raise HTTPException(
                status_code=400,
                detail="source_id can only contain alphanumeric characters, underscores, hyphens, and dots (e.g., RFP-2024, project.alpha, case_123)",
            )

        InputValidator._check_sql_injection(source_id, "source_id")

        return source_id

    @staticmethod
    def validate_product_caller(product_caller: str | None) -> str | None:
        """
        Validate product caller identifier (x-productCaller)

        Args:
            product_caller: Product caller identifier to validate

        Returns:
            Validated product_caller or None

        Raises:
            HTTPException: If validation fails
        """
        if not product_caller:
            return None

        product_caller = product_caller.strip()

        if not product_caller:
            return None

        if len(product_caller) < 1 or len(product_caller) > 50:
            raise HTTPException(
                status_code=400, detail="x-productCaller must be between 1 and 50 characters"
            )

        if not re.match(InputValidator.ALPHANUMERIC_PATTERN, product_caller):
            raise HTTPException(
                status_code=400,
                detail="x-productCaller can only contain alphanumeric characters, hyphens, and underscores",
            )

        # Check for SQL injection patterns
        InputValidator._check_sql_injection(product_caller, "x-productCaller")

        return product_caller

    @staticmethod
    def validate_filename(filename: str) -> str:
        """
        Validate and sanitize filename

        Args:
            filename: Filename to validate

        Returns:
            Safe filename

        Raises:
            HTTPException: If validation fails
        """
        if not filename or not filename.strip():
            raise HTTPException(status_code=400, detail="filename cannot be empty")

        filename = filename.strip()

        # Check for path traversal attempts
        if ".." in filename or "/" in filename or "\\" in filename:
            raise HTTPException(
                status_code=400,
                detail="filename cannot contain path separators or parent directory references",
            )

        if len(filename) > 255:
            raise HTTPException(status_code=400, detail="filename cannot exceed 255 characters")

        # Block dangerous extensions
        dangerous_extensions = [
            ".exe",
            ".bat",
            ".cmd",
            ".sh",
            ".ps1",
            ".vbs",
            ".js",
            ".jar",
            ".com",
            ".scr",
        ]
        file_ext = InputValidator._get_file_extension(filename)

        if file_ext in dangerous_extensions:
            raise HTTPException(
                status_code=400, detail=f"file type {file_ext} is not allowed for security reasons"
            )

        return filename

    @staticmethod
    def validate_file_size(file_size: int, max_size: int = FILE_MAX_SIZE_BYTES) -> None:
        """
        Validate file size

        Args:
            file_size: Size in bytes
            max_size: Maximum allowed size (default 100MB)

        Raises:
            HTTPException: If file is too large
        """
        if file_size <= 0:
            raise HTTPException(status_code=400, detail="file size must be greater than 0")

        if file_size > max_size:
            max_size_mb = max_size / (1024 * 1024)
            file_size_mb = file_size / (1024 * 1024)
            raise HTTPException(
                status_code=413,
                detail=f"file size ({file_size_mb:.2f}MB) exceeds maximum allowed size ({max_size_mb:.0f}MB)",
            )

    @staticmethod
    def validate_file_extension(filename: str, allowed_extensions: set = None) -> str:
        """
        Validate file extension against allowed list

        Args:
            filename: Filename to check
            allowed_extensions: Set of allowed extensions (e.g., {'.pdf', '.xlsx'})

        Returns:
            File extension (lowercase with dot)

        Raises:
            HTTPException: If extension not allowed
        """
        if allowed_extensions is None:
            allowed_extensions = InputValidator.ALLOWED_FILE_EXTENSIONS

        file_ext = InputValidator._get_file_extension(filename)

        if not file_ext or file_ext == ".":
            raise HTTPException(status_code=400, detail="file must have an extension")

        if file_ext not in allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"file type {file_ext} not supported. Allowed types: {', '.join(sorted(allowed_extensions))}",
            )

        return file_ext

    @staticmethod
    def _get_file_extension(filename: str) -> str:
        """
        Extract file extension from filename using standard library

        Args:
            filename: Filename to extract extension from

        Returns:
            File extension (lowercase with dot, e.g., '.pdf') or empty string if no extension
        """
        _, file_ext = os.path.splitext(filename.lower())
        return file_ext

    @staticmethod
    def _check_sql_injection(value: str, field_name: str) -> None:
        """
        Check for SQL injection patterns

        Args:
            value: Value to check
            field_name: Field name for error message

        Raises:
            HTTPException: If SQL injection pattern detected
        """
        value_upper = value.upper()

        for pattern in InputValidator.SQL_INJECTION_PATTERNS:
            if re.search(pattern, value_upper, re.IGNORECASE):
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid {field_name}: contains prohibited characters or SQL keywords",
                )

    @staticmethod
    def sanitize_for_logging(value: str, max_length: int = 200) -> str:
        """
        Sanitize value for safe logging (prevent log injection)

        Args:
            value: Value to sanitize
            max_length: Maximum length before truncation

        Returns:
            Safe string for logging
        """
        if not value:
            return ""

        # Remove newlines and control characters
        safe_value = "".join(char for char in value if char.isprintable() and char not in "\n\r\t")

        # Truncate if too long
        if len(safe_value) > max_length:
            safe_value = safe_value[:max_length] + "..."

        return safe_value

    @staticmethod
    def validate_retrieval_method(retrieval_method: str) -> str:
        """
        Validate retrieval method

        Args:
            retrieval_method: Retrieval method to validate

        Returns:
            Validated retrieval method (lowercase)

        Raises:
            HTTPException: If validation fails
        """
        if not retrieval_method:
            return "hybrid"  # Default value

        valid_methods = ["hybrid", "bm25", "semantic"]
        method_lower = retrieval_method.lower().strip()

        if method_lower not in valid_methods:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid retrieval_method '{retrieval_method}'. Must be one of: {', '.join(valid_methods)}",
            )

        return method_lower

    @staticmethod
    def validate_chunking_strategy(strategy: str) -> str:
        """
        Validate chunking strategy

        Args:
            strategy: Chunking strategy to validate

        Returns:
            Validated chunking strategy (lowercase)

        Raises:
            HTTPException: If validation fails
        """
        if not strategy:
            return "paragraph"  # Default value

        valid_strategies = [
            "paragraph",
            "sentence",
            "fixed_size",
            "meaningful",
            "recursive",
            "semantic",
            "heading_aware",
            "hierarchical",
            "token_based",
        ]
        strategy_lower = strategy.lower().strip()

        if strategy_lower not in valid_strategies:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid chunking_strategy '{strategy}'. Must be one of: {', '.join(valid_strategies)}",
            )

        return strategy_lower

    @staticmethod
    def validate_top_k(top_k: int | None) -> int:
        """
        Validate top_k parameter for retrieval

        Args:
            top_k: Number of results to return

        Returns:
            Validated top_k value

        Raises:
            HTTPException: If validation fails
        """
        if top_k is None:
            return 10  # Default value

        if not isinstance(top_k, int):
            raise HTTPException(status_code=400, detail="top_k must be an integer")

        if top_k < 1 or top_k > 100:
            raise HTTPException(status_code=400, detail="top_k must be between 1 and 100")

        return top_k

    @staticmethod
    def validate_vector_store_type(vector_store_type: str) -> str:
        """
        Validate vector store type

        Args:
            vector_store_type: Vector store type to validate

        Returns:
            Validated vector store type (lowercase)

        Raises:
            HTTPException: If validation fails
        """
        if not vector_store_type:
            return "postgres"  # Default value

        valid_types = ["postgres", "milvus", "aws_managed_postgres", "rds"]
        type_lower = vector_store_type.lower().strip()

        if type_lower not in valid_types:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid vector_store_type '{vector_store_type}'. Must be one of: {', '.join(valid_types)}",
            )

        return type_lower

    @staticmethod
    def validate_topic_modeling_strategy(strategy: str) -> str:
        """
        Validate topic modeling strategy

        Args:
            strategy: Topic modeling strategy to validate

        Returns:
            Validated strategy (lowercase)

        Raises:
            HTTPException: If validation fails
        """
        if not strategy:
            return "bertopic"  # Default value

        valid_strategies = ["bertopic", "lda", "kmeans", "none"]
        strategy_lower = strategy.lower().strip()

        if strategy_lower not in valid_strategies:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid topic_modeling_strategy '{strategy}'. Must be one of: {', '.join(valid_strategies)}",
            )

        return strategy_lower
