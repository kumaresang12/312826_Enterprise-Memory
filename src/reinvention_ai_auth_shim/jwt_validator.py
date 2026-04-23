import logging
import os
from functools import lru_cache

import jwt
import requests
from jwt.algorithms import RSAAlgorithm

logger = logging.getLogger(__name__)

KEYCLOAK_URL: str = os.getenv(
    "KEYCLOAK_URL",
    "https://reinventionai-sandbox.accenture.com/keycloak",
)
REALM: str = os.getenv("KEYCLOAK_REALM", "eng-sandbox1")
CLIENT_ID: str = os.getenv("KEYCLOAK_CLIENT_ID", "ent-mem-backend-core")
ALGORITHMS: list[str] = ["RS256"]
ISSUER: str = f"{KEYCLOAK_URL}/realms/{REALM}"
JWKS_URL: str = f"{ISSUER}/protocol/openid-connect/certs"
_VALID_ISSUERS: tuple[str, str] = (ISSUER.rstrip("/"), ISSUER.rstrip("/") + "/")


def refresh_settings() -> None:
    """Reload auth settings from environment and refresh derived values.

    If issuer/JWKS endpoint changes, clear cached JWKS so the next validation
    fetches keys for the new issuer.
    """
    global KEYCLOAK_URL, REALM, CLIENT_ID, ISSUER, JWKS_URL, _VALID_ISSUERS

    previous_jwks_url = JWKS_URL
    previous_issuer = ISSUER

    KEYCLOAK_URL = os.getenv(
        "KEYCLOAK_URL",
        "https://reinventionai-sandbox.accenture.com/keycloak",
    )
    REALM = os.getenv("KEYCLOAK_REALM", "eng-sandbox1")
    CLIENT_ID = os.getenv("KEYCLOAK_CLIENT_ID", "ent-mem-backend-core")
    ISSUER = f"{KEYCLOAK_URL}/realms/{REALM}"
    JWKS_URL = f"{ISSUER}/protocol/openid-connect/certs"
    _VALID_ISSUERS = (ISSUER.rstrip("/"), ISSUER.rstrip("/") + "/")

    if JWKS_URL != previous_jwks_url or ISSUER != previous_issuer:
        _get_jwks.cache_clear()


@lru_cache(maxsize=1)
def _get_jwks() -> dict:
    verify_ssl = os.getenv("KEYCLOAK_VERIFY_SSL", "true").lower() != "false"
    try:
        response = requests.get(JWKS_URL, timeout=10, verify=verify_ssl)
        response.raise_for_status()
        jwks_data = response.json()
        if not jwks_data.get("keys"):
            raise requests.RequestException("Invalid JWKS response: missing keys")
        logger.info("Fetched JWKS from Keycloak: %d key(s)", len(jwks_data["keys"]))
        return jwks_data
    except requests.exceptions.Timeout:
        logger.error("Timeout fetching JWKS from %s", JWKS_URL)
        raise requests.RequestException("JWKS fetch timeout") from None
    except requests.exceptions.ConnectionError:
        logger.error("Connection error fetching JWKS from %s", JWKS_URL)
        raise requests.RequestException("Cannot connect to Keycloak") from None
    except requests.exceptions.HTTPError as exc:
        logger.error("HTTP error fetching JWKS: %s", exc.response.status_code)
        raise requests.RequestException("Keycloak service unavailable") from exc
    except Exception as exc:
        logger.error("Unexpected error fetching JWKS: %s", exc)
        raise requests.RequestException("JWKS fetch failed") from exc


def _get_signing_key(token: str):
    try:
        headers = jwt.get_unverified_header(token)
    except jwt.exceptions.DecodeError as exc:
        raise ValueError(f"Invalid token header: {exc!s}") from exc

    kid = headers.get("kid")
    if not kid:
        raise ValueError("Token header missing 'kid'")

    jwks = _get_jwks()
    for key in jwks.get("keys", []):
        if key.get("kid") == kid:
            return RSAAlgorithm.from_jwk(key)

    raise ValueError(f"No JWKS key found for kid '{kid}'")


def validate_token(access_token: str) -> dict:
    refresh_settings()

    if not access_token or not access_token.strip():
        raise ValueError("Access token is required")

    if access_token.strip().count(".") != 2:
        raise ValueError("Invalid token format: expected three dot-separated segments")

    try:
        unverified = jwt.decode(
            access_token,
            algorithms=ALGORITHMS,
            options={
                "verify_signature": False,
                "verify_exp": False,
                "verify_aud": False,
                "verify_iss": False,
            },
        )
    except jwt.exceptions.InvalidTokenError as exc:
        logger.error("Failed to read unverified claims: %s", exc)
        raise ValueError("Malformed token") from exc

    raw_aud = unverified.get("aud")
    if raw_aud is None:
        raise ValueError("Token missing audience claim")
    aud_list = [raw_aud] if isinstance(raw_aud, str) else list(raw_aud)
    if CLIENT_ID not in aud_list:
        logger.warning("Audience mismatch — expected '%s', got: %s", CLIENT_ID, raw_aud)
        raise ValueError(f"Invalid audience: expected '{CLIENT_ID}', got {raw_aud!r}")

    try:
        signing_key = _get_signing_key(access_token)
    except requests.RequestException as exc:
        logger.error("JWKS fetch error during token validation: %s", exc)
        raise ValueError("Authentication service unavailable") from exc

    try:
        payload = jwt.decode(
            access_token,
            signing_key,
            algorithms=ALGORITHMS,
            audience=CLIENT_ID,
            leeway=600,
            options={"verify_iss": False},
        )
    except jwt.ExpiredSignatureError:
        logger.warning("Token has expired")
        raise ValueError("Access token has expired") from None
    except jwt.exceptions.InvalidTokenError as exc:
        logger.error("JWT decode error: %s", exc)
        raise ValueError(f"Invalid access token: {exc!s}") from exc

    token_iss = (payload.get("iss") or "").rstrip("/")
    if token_iss not in _VALID_ISSUERS:
        raise ValueError(f"Issuer not allowed: {payload.get('iss')!r}")

    logger.info("Token validated — sub: %s, azp: %s", payload.get("sub"), payload.get("azp"))
    return payload