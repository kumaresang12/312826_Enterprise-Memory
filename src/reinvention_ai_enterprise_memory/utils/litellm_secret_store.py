"""
Secret store abstraction for LiteLLM credentials.

Backends:
- aws: AWS Secrets Manager (recommended for non-local environments)
- file: encrypted JSON file for local/dev usage
"""

from __future__ import annotations

import base64
import json
import logging
import os
from pathlib import Path
from threading import Lock

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)


class LiteLLMSecretStore:
    """Resolves and persists LiteLLM secrets outside tenant config tables."""

    _file_lock: Lock = Lock()

    def __init__(self) -> None:
        self.backend = os.getenv("LITELLM_SECRET_BACKEND", "file").strip().lower()

    def get_secret(self, secret_ref: str | None) -> str | None:
        if not secret_ref:
            return None

        if self.backend == "aws":
            return self._get_secret_aws(secret_ref)
        return self._get_secret_file(secret_ref)

    def set_secret(self, secret_ref: str, secret_value: str) -> str:
        if not secret_ref:
            raise ValueError("secret_ref is required")
        if not secret_value:
            raise ValueError("secret_value is required")

        if self.backend == "aws":
            self._set_secret_aws(secret_ref, secret_value)
            return secret_ref

        self._set_secret_file(secret_ref, secret_value)
        return secret_ref

    def _get_secret_aws(self, secret_ref: str) -> str | None:
        try:
            import boto3
            from botocore.exceptions import ClientError
        except Exception as exc:
            raise RuntimeError(
                "AWS secret backend requires boto3/botocore dependencies"
            ) from exc

        region = os.getenv("AWS_REGION", "us-east-1")
        client = boto3.client("secretsmanager", region_name=region)

        try:
            response = client.get_secret_value(SecretId=secret_ref)
        except ClientError as exc:
            logger.error(
                "Failed retrieving LiteLLM secret from AWS (has_secret_ref=%s)",
                bool(secret_ref),
            )
            raise RuntimeError("Unable to read LiteLLM secret from AWS Secrets Manager") from exc

        secret_text = response.get("SecretString")
        if secret_text is None and response.get("SecretBinary") is not None:
            secret_text = base64.b64decode(response["SecretBinary"]).decode("utf-8")
        return secret_text

    def _set_secret_aws(self, secret_ref: str, secret_value: str) -> None:
        try:
            import boto3
            from botocore.exceptions import ClientError
        except Exception as exc:
            raise RuntimeError(
                "AWS secret backend requires boto3/botocore dependencies"
            ) from exc

        region = os.getenv("AWS_REGION", "us-east-1")
        client = boto3.client("secretsmanager", region_name=region)

        try:
            client.describe_secret(SecretId=secret_ref)
            client.put_secret_value(SecretId=secret_ref, SecretString=secret_value)
        except ClientError as exc:
            code = (exc.response or {}).get("Error", {}).get("Code", "")
            if code == "ResourceNotFoundException":
                try:
                    client.create_secret(Name=secret_ref, SecretString=secret_value)
                    return
                except ClientError as create_exc:
                    raise RuntimeError(
                        "Unable to write LiteLLM secret to AWS Secrets Manager"
                    ) from create_exc
            raise RuntimeError("Unable to write LiteLLM secret to AWS Secrets Manager") from exc

    def _secrets_file_path(self) -> Path:
        path = os.getenv(
            "LITELLM_SECRETS_FILE_PATH",
            "./dev_setup/litellm_secrets.secure.json",
        )
        return Path(path)

    def _fernet(self) -> Fernet:
        key = os.getenv("LITELLM_SECRETS_FILE_KEY")
        if not key:
            raise RuntimeError(
                "LITELLM_SECRETS_FILE_KEY is required when LITELLM_SECRET_BACKEND=file"
            )
        return Fernet(key.encode("utf-8"))

    def _load_file_store(self, path: Path) -> dict[str, str]:
        if not path.exists():
            return {}
        raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            return {}
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise RuntimeError("Invalid encrypted secrets file format")
        return {str(k): str(v) for k, v in data.items()}

    def _persist_file_store(self, path: Path, data: dict[str, str]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except Exception:
            logger.warning(
                "Failed setting permissions on LiteLLM secrets file",
                exc_info=True,
            )

    def _get_secret_file(self, secret_ref: str) -> str | None:
        path = self._secrets_file_path()
        cipher = self._fernet()

        with LiteLLMSecretStore._file_lock:
            data = self._load_file_store(path)
            enc_value = data.get(secret_ref)
            if not enc_value:
                return None
            try:
                return cipher.decrypt(enc_value.encode("utf-8")).decode("utf-8")
            except InvalidToken as exc:
                raise RuntimeError(
                    "Unable to decrypt LiteLLM secret from local secure store"
                ) from exc

    def _set_secret_file(self, secret_ref: str, secret_value: str) -> None:
        path = self._secrets_file_path()
        cipher = self._fernet()
        encrypted = cipher.encrypt(secret_value.encode("utf-8")).decode("utf-8")

        with LiteLLMSecretStore._file_lock:
            data = self._load_file_store(path)
            data[secret_ref] = encrypted
            self._persist_file_store(path, data)
