"""
Zip ingestion expansion utility.
Expands uploaded zip files into individual UploadFile items and applies
the same extension/size validation used by normal ingestion.
"""

import mimetypes
from io import BytesIO
from pathlib import PurePosixPath
from tempfile import SpooledTemporaryFile
import zipfile

from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from src.reinvention_ai_enterprise_memory.utils.validator import InputValidator


class ZipIngestion:
    """Expands compressed uploads while preserving downstream ingestion flow."""

    @staticmethod
    def _build_rejection(
        filename: str,
        reason: str,
        source_zip: str | None = None,
        actual_size_bytes: int | None = None,
        allowed_size_bytes: int | None = None,
    ) -> dict:
        rejection = {
            "filename": filename,
            "reason": reason,
        }
        if source_zip:
            rejection["source_zip"] = source_zip
        if actual_size_bytes is not None:
            rejection["actual_size_bytes"] = actual_size_bytes
        if allowed_size_bytes is not None:
            rejection["allowed_size_bytes"] = allowed_size_bytes
        return rejection

    @staticmethod
    def is_zip_file(filename: str, content_type: str | None) -> bool:
        """Detect upload ZIP payload via extension or zip-specific content-type.

        Do not infer ZIP from magic bytes to avoid unpacking ZIP-based document
        formats like .xlsx/.docx/.pptx.
        """
        ext_zip = filename.lower().endswith(".zip")
        content_type_zip = (content_type or "").lower() in InputValidator.ZIP_CONTENT_TYPES
        return ext_zip or content_type_zip

    @staticmethod
    def _validate_zip_entry_name(entry_name: str) -> str:
        """Reject path traversal entries and return safe leaf filename."""
        normalized = PurePosixPath(entry_name)
        if normalized.is_absolute() or ".." in normalized.parts:
            raise HTTPException(status_code=400, detail=f"Invalid zip entry path: {entry_name}")

        leaf_name = normalized.name
        if not leaf_name:
            raise HTTPException(status_code=400, detail=f"Invalid zip entry name: {entry_name}")

        return InputValidator.validate_filename(leaf_name)

    @staticmethod
    def _create_upload_file(filename: str, file_bytes: bytes, content_type: str) -> UploadFile:
        """Create UploadFile compatible with existing batch ingestion service."""
        spooled_file = SpooledTemporaryFile(max_size=10 * 1024 * 1024)
        spooled_file.write(file_bytes)
        spooled_file.seek(0)
        return UploadFile(
            file=spooled_file,
            filename=filename,
            headers=Headers({"content-type": content_type}),
        )

    async def expand_and_validate_uploads(self, files: list[UploadFile]) -> tuple[list[UploadFile], list[dict]]:
        """
        Expand zip files and validate each resulting file.

        Returns:
            Tuple of (valid_uploads, rejected_files)
        """
        expanded_files: list[UploadFile] = []
        rejected_files: list[dict] = []
        total_extracted_files = 0
        total_zip_uploads = 0

        for upload in files:
            if not upload.filename:
                raise HTTPException(status_code=400, detail="Each file must have a filename")

            validated_filename = InputValidator.validate_filename(upload.filename)
            file_bytes = await upload.read()

            try:
                InputValidator.validate_file_size(len(file_bytes))
            except HTTPException:
                rejected_files.append(
                    self._build_rejection(
                        filename=validated_filename,
                        reason=f"file '{validated_filename}' size ({len(file_bytes) / (1024 * 1024):.2f}MB) exceeds maximum allowed size ({InputValidator.FILE_MAX_SIZE_BYTES / (1024 * 1024):.0f}MB)",
                        actual_size_bytes=len(file_bytes),
                        allowed_size_bytes=InputValidator.FILE_MAX_SIZE_BYTES,
                    )
                )
                continue

            is_zip_upload = self.is_zip_file(validated_filename, upload.content_type)

            if not is_zip_upload:
                try:
                    InputValidator.validate_file_extension(validated_filename)
                except HTTPException as exc:
                    rejected_files.append(
                        self._build_rejection(
                            filename=validated_filename,
                            reason=str(exc.detail),
                        )
                    )
                    continue
                content_type = upload.content_type or "application/octet-stream"
                expanded_files.append(
                    self._create_upload_file(validated_filename, file_bytes, content_type)
                )
                continue

            total_zip_uploads += 1
            if total_zip_uploads > InputValidator.ZIP_MAX_UPLOADS_PER_REQUEST:
                rejected_files.append(
                    self._build_rejection(
                        filename=validated_filename,
                        reason=(
                            "Maximum ZIP uploads per request exceeded "
                            f"({InputValidator.ZIP_MAX_UPLOADS_PER_REQUEST})"
                        ),
                    )
                )
                continue

            try:
                with zipfile.ZipFile(BytesIO(file_bytes)) as zip_file:
                    zip_entries = [entry for entry in zip_file.infolist() if not entry.is_dir()]
                    zip_uncompressed_size = 0

                    if not zip_entries:
                        rejected_files.append(
                            self._build_rejection(
                                filename=validated_filename,
                                reason=f"Zip file {validated_filename} contains no files",
                            )
                        )
                        continue

                    if len(zip_entries) > InputValidator.ZIP_MAX_ENTRIES:
                        rejected_files.append(
                            self._build_rejection(
                                filename=validated_filename,
                                reason=(
                                    f"Zip file {validated_filename} exceeds maximum entries "
                                    f"({InputValidator.ZIP_MAX_ENTRIES})"
                                ),
                            )
                        )
                        continue

                    if total_extracted_files >= InputValidator.ZIP_MAX_EXTRACTED_FILES_PER_REQUEST:
                        rejected_files.append(
                            self._build_rejection(
                                filename=validated_filename,
                                reason=(
                                    "Maximum extracted files per request exceeded "
                                    f"({InputValidator.ZIP_MAX_EXTRACTED_FILES_PER_REQUEST})"
                                ),
                            )
                        )
                        continue

                    for entry in zip_entries:
                        raw_entry_name = entry.filename
                        try:
                            if total_extracted_files >= InputValidator.ZIP_MAX_EXTRACTED_FILES_PER_REQUEST:
                                rejected_files.append(
                                    self._build_rejection(
                                        filename=validated_filename,
                                        reason=(
                                            "Maximum extracted files per request exceeded "
                                            f"({InputValidator.ZIP_MAX_EXTRACTED_FILES_PER_REQUEST})"
                                        ),
                                        source_zip=validated_filename,
                                    )
                                )
                                break

                            if entry.flag_bits & 0x1:
                                rejected_files.append(
                                    self._build_rejection(
                                        filename=raw_entry_name,
                                        reason=(
                                            "Encrypted or password-protected zip entries are not supported"
                                        ),
                                        source_zip=validated_filename,
                                    )
                                )
                                total_extracted_files += 1
                                continue

                            if entry.file_size > 0:
                                if entry.compress_size <= 0:
                                    rejected_files.append(
                                        self._build_rejection(
                                            filename=raw_entry_name,
                                            reason="Invalid zip entry compression metadata",
                                            source_zip=validated_filename,
                                        )
                                    )
                                    total_extracted_files += 1
                                    continue

                                compression_ratio = entry.file_size / entry.compress_size
                                if compression_ratio > InputValidator.ZIP_MAX_COMPRESSION_RATIO:
                                    rejected_files.append(
                                        self._build_rejection(
                                            filename=raw_entry_name,
                                            reason=(
                                                f"Zip entry compression ratio ({compression_ratio:.2f}) exceeds allowed "
                                                f"threshold ({InputValidator.ZIP_MAX_COMPRESSION_RATIO:.2f})"
                                            ),
                                            source_zip=validated_filename,
                                        )
                                    )
                                    total_extracted_files += 1
                                    continue

                            safe_name = self._validate_zip_entry_name(raw_entry_name)

                            if safe_name.lower().endswith(".zip"):
                                rejected_files.append(
                                    self._build_rejection(
                                        filename=safe_name,
                                        reason="Nested zip files are not allowed",
                                        source_zip=validated_filename,
                                    )
                                )
                                total_extracted_files += 1
                                continue

                            # Pre-decompression size checks to prevent zip bomb attacks
                            # Use entry.file_size (metadata) to avoid decompressing oversized entries
                            entry_uncompressed_size = entry.file_size
                            if entry_uncompressed_size <= 0:
                                rejected_files.append(
                                    self._build_rejection(
                                        filename=safe_name,
                                        reason="file size must be greater than 0",
                                        source_zip=validated_filename,
                                        actual_size_bytes=entry_uncompressed_size,
                                        allowed_size_bytes=InputValidator.FILE_MAX_SIZE_BYTES,
                                    )
                                )
                                total_extracted_files += 1
                                continue

                            # Reject individual entries exceeding FILE_MAX_SIZE_BYTES before decompression
                            if entry_uncompressed_size > InputValidator.FILE_MAX_SIZE_BYTES:
                                rejected_files.append(
                                    self._build_rejection(
                                        filename=safe_name,
                                        reason=(
                                            f"file '{safe_name}' size ({entry_uncompressed_size / (1024 * 1024):.2f}MB) "
                                            f"exceeds maximum allowed size ({InputValidator.FILE_MAX_SIZE_BYTES / (1024 * 1024):.0f}MB)"
                                        ),
                                        source_zip=validated_filename,
                                        actual_size_bytes=entry_uncompressed_size,
                                        allowed_size_bytes=InputValidator.FILE_MAX_SIZE_BYTES,
                                    )
                                )
                                total_extracted_files += 1
                                continue

                            # Reject if total uncompressed size would exceed limit (before decompression)
                            if zip_uncompressed_size + entry_uncompressed_size > InputValidator.ZIP_MAX_TOTAL_UNCOMPRESSED_BYTES:
                                rejected_files.append(
                                    self._build_rejection(
                                        filename=validated_filename,
                                        reason=(
                                            "Total uncompressed zip size exceeds allowed limit "
                                            f"({InputValidator.ZIP_MAX_TOTAL_UNCOMPRESSED_BYTES // (1024 * 1024)}MB)"
                                        ),
                                        source_zip=validated_filename,
                                    )
                                )
                                break

                            # Only decompress after all size checks pass
                            entry_bytes = zip_file.read(entry)

                            # Verify actual decompressed size matches metadata (safety check)
                            actual_entry_size = len(entry_bytes)
                            if actual_entry_size != entry_uncompressed_size:
                                # Log discrepancy but don't reject (could be legitimate)
                                import logging
                                logger = logging.getLogger(__name__)
                                logger.warning(
                                    f"ZIP entry size mismatch: metadata={entry_uncompressed_size}, "
                                    f"actual={actual_entry_size} for {safe_name}"
                                )

                            zip_uncompressed_size += actual_entry_size

                            InputValidator.validate_file_extension(safe_name)

                            guessed_content_type = (
                                mimetypes.guess_type(safe_name)[0] or "application/octet-stream"
                            )
                            expanded_files.append(
                                self._create_upload_file(
                                    filename=safe_name,
                                    file_bytes=entry_bytes,
                                    content_type=guessed_content_type,
                                )
                            )
                            total_extracted_files += 1
                        except HTTPException as exc:
                            rejected_files.append(
                                self._build_rejection(
                                    filename=raw_entry_name,
                                    reason=str(exc.detail),
                                    source_zip=validated_filename,
                                )
                            )
                            total_extracted_files += 1
                            continue
            except zipfile.BadZipFile:
                rejected_files.append(
                    self._build_rejection(
                        filename=validated_filename,
                        reason=f"Invalid zip file: {validated_filename}",
                    )
                )
                continue

        return expanded_files, rejected_files
