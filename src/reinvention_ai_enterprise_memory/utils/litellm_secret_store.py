"""
Secret store abstraction for LiteLLM credentials.

Backends:
- env: plain .env values for local/dev usage
- ssm: AWS Systems Manager Parameter Store (recommended for non-local environments)
"""

from __future__ import annotations

import logging
import os
from threading import Lock

from dotenv import load_dotenv, set_key

logger = logging.getLogger(__name__)


class LiteLLMSecretStore:
    """Resolves and persists LiteLLM secrets outside tenant config tables."""

    _env_lock: Lock = Lock()

    def __init__(self) -> None:
        load_dotenv()
        self.backend = os.getenv("LITELLM_SECRET_BACKEND", "env").strip().lower()
        if self.backend == "aws":
            # Backward compatibility with prior naming.
            self.backend = "ssm"

    def get_secret(self, secret_ref: str | None) -> str | None:
        if not secret_ref:
            return None

        if self.backend == "ssm":
            return self._get_secret_ssm(secret_ref)
        return self._get_secret_env(secret_ref)

    def set_secret(self, secret_ref: str, secret_value: str) -> str:
        if not secret_ref:
            raise ValueError("secret_ref is required")
        if not secret_value:
            raise ValueError("secret_value is required")

        if self.backend == "ssm":
            self._set_secret_ssm(secret_ref, secret_value)
            return secret_ref

        self._set_secret_env(secret_ref, secret_value)
        return secret_ref

    def _get_secret_ssm(self, secret_ref: str) -> str | None:
        try:
            import boto3
            from botocore.exceptions import ClientError
        except Exception as exc:
            raise RuntimeError(
                "AWS secret backend requires boto3/botocore dependencies"
            ) from exc

        region = os.getenv("AWS_REGION", "us-east-1")
        client = boto3.client("ssm", region_name=region)

        try:
            response = client.get_parameter(Name=secret_ref, WithDecryption=True)
        except ClientError as exc:
            logger.error(
                "Failed retrieving LiteLLM secret from AWS SSM (has_secret_ref=%s)",
                bool(secret_ref),
            )
            raise RuntimeError("Unable to read LiteLLM secret from AWS SSM Parameter Store") from exc

        parameter = response.get("Parameter") or {}
        return parameter.get("Value")

    def _set_secret_ssm(self, secret_ref: str, secret_value: str) -> None:
        try:
            import boto3
            from botocore.exceptions import ClientError
        except Exception as exc:
            raise RuntimeError(
                "AWS secret backend requires boto3/botocore dependencies"
            ) from exc

        region = os.getenv("AWS_REGION", "us-east-1")
        client = boto3.client("ssm", region_name=region)

        try:
            client.put_parameter(
                Name=secret_ref,
                Value=secret_value,
                Type="SecureString",
                Overwrite=True,
            )
        except ClientError as exc:
            raise RuntimeError("Unable to write LiteLLM secret to AWS SSM Parameter Store") from exc

    def _env_file_path(self) -> str:
        return os.getenv("LITELLM_ENV_FILE_PATH", ".env")

    def _normalize_env_key(self, secret_ref: str) -> str:
        normalized = []
        for ch in secret_ref:
            if ch.isalnum():
                normalized.append(ch.upper())
            else:
                normalized.append("_")
        return "".join(normalized)

    def _env_var_name(self, secret_ref: str) -> str:
        prefix = os.getenv("LITELLM_ENV_VAR_PREFIX", "LITELLM_SECRET")
        return f"{prefix}_{self._normalize_env_key(secret_ref)}"

    def _get_secret_env(self, secret_ref: str) -> str | None:
        env_name = self._env_var_name(secret_ref)
        return os.getenv(env_name)

    def _set_secret_env(self, secret_ref: str, secret_value: str) -> None:
        env_name = self._env_var_name(secret_ref)

        with LiteLLMSecretStore._env_lock:
            os.environ[env_name] = secret_value
            env_path = self._env_file_path()
            try:
                set_key(env_path, env_name, secret_value)
            except Exception:
                logger.warning(
                    "Failed persisting LiteLLM secret to .env file",
                    exc_info=True,
                )
