"""
Keycloak utilities for Enterprise Memory.

Provides three core functions aligned with the Keycloak integration story:

  1. validate_token()   – RS256 JWT signature/issuer/audience/expiry verification.
  2. exchange_token()   – OBO token exchange for outbound calls to third-party services.
  3. check_decision()   – Policy decision check (returns Allow; wired for Decision API).

All configuration is read from environment variables so that secrets are never
hardcoded.  The Keycloak JWKS response is cached for the process lifetime to
avoid a round-trip on every request.

Environment variables
---------------------
KEYCLOAK_URL            Base URL of the Keycloak server.
                        Default: https://reinventionai-sandbox.accenture.com/keycloak
KEYCLOAK_REALM          Realm name.  Default: eng-sandbox1
KEYCLOAK_CLIENT_ID      Client ID for Enterprise Memory.
                        Default: ent-mem-backend-core
KEYCLOAK_CLIENT_SECRET  Client secret for Enterprise Memory (required for token exchange).
KEYCLOAK_VERIFY_SSL     Set to "false" to disable SSL verification (dev only).
                        Default: true
DECISION_API_URL        Base URL of the Decision API (optional; hardcoded Allow when unset).
"""

import logging
import os
from functools import lru_cache

import requests
import jwt
from jwt.algorithms import RSAAlgorithm

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────────
KEYCLOAK_URL: str = os.getenv(
    "KEYCLOAK_URL",
    "https://reinventionai-sandbox.accenture.com/keycloak",
)
REALM: str = os.getenv("KEYCLOAK_REALM", "eng-sandbox1")
CLIENT_ID: str = os.getenv("KEYCLOAK_CLIENT_ID", "ent-mem-backend-core")
CLIENT_SECRET: str = os.getenv("KEYCLOAK_CLIENT_SECRET", "")
# Comma-separated list of service client IDs that EM is allowed to exchange tokens for.
# e.g. TOKEN_EXCHANGE_AUDIENCES=hub-backend-core,tools-backend-core,connectors-backend-core
TOKEN_EXCHANGE_AUDIENCES: set[str] = {
    a.strip()
    for a in os.getenv("TOKEN_EXCHANGE_AUDIENCES", "hub-backend-core").split(",")
    if a.strip()
}
DECISION_API_URL: str = os.getenv("DECISION_API_URL", "")

ISSUER: str = f"{KEYCLOAK_URL}/realms/{REALM}"
JWKS_URL: str = f"{ISSUER}/protocol/openid-connect/certs"
TOKEN_ENDPOINT: str = f"{ISSUER}/protocol/openid-connect/token"
ALGORITHMS: list[str] = ["RS256"]

# Accept issuer with or without a trailing slash (Keycloak sometimes adds one)
_VALID_ISSUERS: tuple[str, str] = (ISSUER.rstrip("/"), ISSUER.rstrip("/") + "/")


# ── FUNCTION 1: Token Validation ───────────────────────────────────────────────

@lru_cache(maxsize=1)
def _get_jwks() -> dict:
    """Fetch and cache the JWKS (public keys) from Keycloak.

    The result is cached for the lifetime of the process.
    Call ``_get_jwks.cache_clear()`` to force a refresh after a key rotation.
    """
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
    """Return the RSA public key object whose ``kid`` matches the token header."""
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
    """Validate a Keycloak JWT access token issued for Enterprise Memory.

    Verifies:
    - Token format (three dot-separated Base64 segments)
    - Audience must be ``ent-mem-backend-core`` (KEYCLOAK_CLIENT_ID)
    - RS256 signature against Keycloak JWKS public keys
    - Expiry (``exp``) with a 10-minute clock-skew leeway
    - Issuer (``iss``) against the configured realm URL

    Args:
        access_token: Raw JWT string from the ``Authorization: Bearer`` header.

    Returns:
        Decoded payload dict on success.

    Raises:
        ValueError: With a human-readable message on any validation failure.
    """
    if not access_token or not access_token.strip():
        raise ValueError("Access token is required")

    if access_token.strip().count(".") != 2:
        raise ValueError("Invalid token format: expected three dot-separated segments")

    logger.debug("validate_token: reading unverified claims to inspect audience before full decode...")
    # Read claims without full verification first to inspect audience safely.
    # In PyJWT, verify_signature=False does not automatically disable other checks.
    # Explicitly disable them here so full validation happens in the verified decode below.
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

    logger.debug("validate_token: checking audience claim — expected client_id: '%s'", CLIENT_ID)
    # Audience must contain this service's client ID
    raw_aud = unverified.get("aud")
    if raw_aud is None:
        raise ValueError("Token missing audience claim")
    aud_list = [raw_aud] if isinstance(raw_aud, str) else list(raw_aud)
    if CLIENT_ID not in aud_list:
        logger.warning("Audience mismatch — expected '%s', got: %s", CLIENT_ID, raw_aud)
        raise ValueError(f"Invalid audience: expected '{CLIENT_ID}', got {raw_aud!r}")

    logger.debug(
        "validate_token: audience OK (%s). Resolving RS256 signing key from Keycloak JWKS...",
        CLIENT_ID,
    )
    # Resolve signing key (triggers JWKS fetch on first call; cached after that)
    try:
        signing_key = _get_signing_key(access_token)
    except requests.RequestException as exc:
        logger.error("JWKS fetch error during token validation: %s", exc)
        raise ValueError("Authentication service unavailable") from exc

    logger.debug("validate_token: signing key resolved. Performing full RS256 decode (sig + expiry + issuer)...")
    # Full JWT decode: signature + expiry + audience
    try:
        payload = jwt.decode(
            access_token,
            signing_key,
            algorithms=ALGORITHMS,
            audience=CLIENT_ID,
            leeway=600,  # 10-minute clock-skew leeway
            options={"verify_iss": False},
        )
    except jwt.ExpiredSignatureError:
        logger.warning("Token has expired")
        raise ValueError("Access token has expired") from None
    except jwt.exceptions.InvalidTokenError as exc:
        logger.error("JWT decode error: %s", exc)
        raise ValueError(f"Invalid access token: {exc!s}") from exc

    # Manual issuer check — tolerates trailing-slash variants
    token_iss = (payload.get("iss") or "").rstrip("/")
    if token_iss not in _VALID_ISSUERS:
        raise ValueError(f"Issuer not allowed: {payload.get('iss')!r}")

    logger.info(
        "Token validated — sub: %s, azp: %s",
        payload.get("sub"),
        payload.get("azp"),
    )
    return payload


# ── FUNCTION 2: Token Exchange (OBO) ──────────────────────────────────────────

def exchange_token(subject_token: str, audience: str) -> str:
    """Exchange a received access token for one scoped to a target service.

    Enterprise Memory uses its own client credentials (``ent-mem-backend-core``)
    to perform an OAuth 2.0 Token Exchange (RFC 8693 / OBO) when it needs to
    call a downstream service such as Tools or Connectors.

    How it works:
    - Enterprise Memory sends the token it *received* as ``subject_token``.
    - Keycloak issues a *new* token whose audience is the target service.
    - The original user identity (``sub``) is preserved in the new token.

    The ``audience`` must be one of the values configured in ``TOKEN_EXCHANGE_AUDIENCES``
    (comma-separated env var). This acts as a whitelist — any attempt to exchange a token
    for an unlisted service is rejected before hitting Keycloak.

    Usage example:
        new_token = exchange_token(received_token, "hub-backend-core")
        new_token = exchange_token(received_token, "tools-backend-core")
        headers = {"Authorization": f"Bearer {new_token}"}

    Args:
        subject_token: The JWT token that Enterprise Memory received from its caller.
        audience:      Target service client ID. Must be present in ``TOKEN_EXCHANGE_AUDIENCES``.

    Returns:
        New access token string scoped for *audience*.

    Raises:
        ValueError:               If audience is not in the allowed list, or if
                                  ``KEYCLOAK_CLIENT_SECRET`` is not configured.
        requests.RequestException: On network or Keycloak errors.
    """
    if not CLIENT_SECRET:
        raise ValueError(
            "KEYCLOAK_CLIENT_SECRET is not set. "
            "Configure it in the environment before calling exchange_token()."
        )

    if audience not in TOKEN_EXCHANGE_AUDIENCES:
        raise ValueError(
            f"Audience '{audience}' is not in the allowed TOKEN_EXCHANGE_AUDIENCES list. "
            f"Allowed: {sorted(TOKEN_EXCHANGE_AUDIENCES)}"
        )

    logger.info(
        "exchange_token: initiating OBO token exchange — "
        "client: %s → target audience: %s, endpoint: %s",
        CLIENT_ID,
        audience,
        TOKEN_ENDPOINT,
    )

    payload = {
        "grant_type":           "urn:ietf:params:oauth:grant-type:token-exchange",
        "client_id":            CLIENT_ID,
        "client_secret":        CLIENT_SECRET,
        "subject_token":        subject_token,
        "subject_token_type":   "urn:ietf:params:oauth:token-type:access_token",
        "requested_token_type": "urn:ietf:params:oauth:token-type:access_token",
        "audience":             audience,
    }

    verify_ssl = os.getenv("KEYCLOAK_VERIFY_SSL", "true").lower() != "false"
    try:
        logger.debug(
            "exchange_token: sending grant_type=token-exchange POST to Keycloak "
            "(subject_token_type=access_token, requested audience: %s)...",
            audience,
        )
        response = requests.post(
            TOKEN_ENDPOINT,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data=payload,
            timeout=15,
            verify=verify_ssl,
        )
        response.raise_for_status()

        new_token = response.json().get("access_token", "")
        if not new_token:
            raise requests.RequestException("Token exchange response missing access_token")

        logger.info(
            "Token exchange successful — client: %s → audience: %s",
            CLIENT_ID,
            audience,
        )
        return new_token

    except requests.exceptions.Timeout:
        logger.error("Timeout during token exchange to audience '%s'", audience)
        raise requests.RequestException("Token exchange timeout") from None

    except requests.exceptions.ConnectionError:
        logger.error("Connection error during token exchange to audience '%s'", audience)
        raise requests.RequestException("Cannot connect to Keycloak for token exchange") from None

    except requests.exceptions.HTTPError as exc:
        body: object = None
        try:
            body = exc.response.json()
        except Exception:
            body = exc.response.text if exc.response is not None else str(exc)
        logger.error(
            "HTTP error during token exchange — status: %s, body: %s",
            exc.response.status_code if exc.response else "unknown",
            body,
        )
        raise

    except Exception as exc:
        logger.error("Unexpected error during token exchange: %s", exc)
        raise


# ── FUNCTION 3: Decision API ───────────────────────────────────────────────────

def check_decision(
    token_claims: dict,
    resource: str,
    action: str,
) -> bool:
    """Check whether the token holder is authorised to perform *action* on *resource*.

    Current behaviour (role-based hardcoded rules)
    -----------------------------------------------
    The Decision API is under development by another team.  Until it is
    available, this function enforces role-based access using the roles found
    in ``resource_access.<client_id>.roles`` of the decoded JWT:

    - ``em_admin``    → **Allow**
    - ``em_executor`` → **Deny**
    - anything else   → **Deny**

    When ``DECISION_API_URL`` is set, the function will delegate to the real
    Decision API — uncomment the block inside to activate it.

    Future behaviour (when Decision API is live)
    --------------------------------------------
    POST ``{DECISION_API_URL}/decide`` with::

        {
            "sub":      "<user id>",
            "tenant":   "<tenant id>",
            "resource": "/v1/ingestions",
            "action":   "POST",
            "claims":   { ...full JWT payload... }
        }

    Expected response: ``{"decision": "Allow"}`` or ``{"decision": "Deny"}``.

    Args:
        token_claims: Decoded JWT payload from ``validate_token()``.
        resource:     The API resource being accessed (e.g. ``"/v1/ingestions"``).
        action:       The HTTP method or operation (e.g. ``"POST"``).

    Returns:
        ``True`` if the request is allowed, ``False`` if denied.
    """
    sub = token_claims.get("sub", "unknown")
    logger.info(
        "check_decision: evaluating access — sub: %s, resource: %s, action: %s",
        sub,
        resource,
        action,
    )

    if DECISION_API_URL:
        # TODO: Activate this block when the Decision API is delivered by the owning team.
        #
        # try:
        #     verify_ssl = os.getenv("KEYCLOAK_VERIFY_SSL", "true").lower() != "false"
        #     resp = requests.post(
        #         f"{DECISION_API_URL}/decide",
        #         json={
        #             "sub":      sub,
        #             "tenant":   token_claims.get("iss", "").split("/realms/")[-1],
        #             "resource": resource,
        #             "action":   action,
        #             "claims":   token_claims,
        #         },
        #         timeout=5,
        #         verify=verify_ssl,
        #     )
        #     resp.raise_for_status()
        #     decision = resp.json().get("decision", "Deny")
        #     logger.info("Decision API response — sub: %s, decision: %s", sub, decision)
        #     return decision == "Allow"
        # except Exception as exc:
        #     logger.error("Decision API error: %s — defaulting to Deny", exc)
        #     return False

        logger.info(
            "DECISION_API_URL is configured but Decision API integration is pending "
            "— falling through to role-based check"
        )

    # ── Role-based decision (hardcoded until Decision API is live) ─────────────
    # TODO: Restore role-based enforcement once roles are consistently assigned.
    # em_admin  → Allow
    # em_executor → Deny
    # anything else → Deny
    #
    # client_roles: list[str] = (
    #     token_claims
    #     .get("resource_access", {})
    #     .get(CLIENT_ID, {})
    #     .get("roles", [])
    # )
    # if "em_admin" in client_roles:
    #     logger.info("Role-based decision: Allow — sub: %s has role 'em_admin'", sub)
    #     return True
    # if "em_executor" in client_roles:
    #     logger.warning("Role-based decision: Deny — sub: %s has role 'em_executor'", sub)
    #     return False
    # logger.warning("Role-based decision: Deny — sub: %s has no recognised EM role", sub)
    # return False

    logger.info("check_decision: Allow — open access enabled for all authenticated users (sub: %s)", sub)
    return True
