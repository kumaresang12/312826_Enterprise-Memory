"""Symmetric encryption for connector secrets persisted at rest.

Connector knowledge sources (API key/token, MCP auth token) keep their secret
in ``em_knowledge.auth_token_encrypted`` as Fernet ciphertext. The key comes
from ``EM_SECRET_ENCRYPTION_KEY`` (see config). We **fail closed**: if no key is
configured, encryption raises rather than silently storing plaintext — matching
the existing "GitHub PAT is never persisted" precedent in store.py.
"""
from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from .config import settings


class SecretEncryptionError(RuntimeError):
    """Raised when a secret cannot be encrypted/decrypted (e.g. no key)."""


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = settings.secret_encryption_key
    if not key:
        raise SecretEncryptionError(
            "EM_SECRET_ENCRYPTION_KEY is not set — refusing to handle connector "
            "secrets. Generate one with "
            "`python -c \"from cryptography.fernet import Fernet;"
            "print(Fernet.generate_key().decode())\"`."
        )
    try:
        return Fernet(key.encode() if isinstance(key, str) else key)
    except (ValueError, TypeError) as exc:
        raise SecretEncryptionError(
            "EM_SECRET_ENCRYPTION_KEY is not a valid Fernet key (expect urlsafe-"
            "base64, 32 bytes)."
        ) from exc


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a secret to a urlsafe-base64 token string.

    Raises ``SecretEncryptionError`` when no key is configured.
    """
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a token produced by :func:`encrypt_secret`.

    Raises ``SecretEncryptionError`` when no key is configured or the
    ciphertext is invalid/forged.
    """
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise SecretEncryptionError("could not decrypt secret (wrong key or corrupt data)") from exc
