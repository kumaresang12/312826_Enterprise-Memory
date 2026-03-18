"""
FastAPI security dependency for Enterprise Memory.

Validates the incoming Bearer token using ``validate_token()`` from the
Keycloak utility module, runs the Decision API check, and returns a
``TokenClaims`` object that downstream endpoint handlers can consume.

Usage in an endpoint::

    from src.reinvention_ai_enterprise_memory.core.auth import (
        TokenClaims,
        get_token_claims,
    )

    @app.post("/v1/ingestions")
    async def create_ingestion(
        token_claims: TokenClaims = Depends(get_token_claims),
        ...
    ):
        realm_id = token_claims.realm_id   # Keycloak realm — extracted from JWT iss
        user_id  = token_claims.user_id
"""

import logging
from dataclasses import dataclass, field

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.reinvention_ai_enterprise_memory.utils.keycloak import (
    check_decision,
    validate_token,
)

logger = logging.getLogger(__name__)

# Shared HTTPBearer scheme — FastAPI infers the OpenAPI security requirement from this,
# so all endpoints that Depend on get_token_claims will show the Authorize button in Swagger.
_bearer = HTTPBearer(auto_error=True)


@dataclass
class TokenClaims:
    """Verified JWT claims extracted from the incoming Bearer token.

    Attributes:
        realm_id: Keycloak realm name resolved from the JWT issuer (e.g. ``eng-sandbox1``).
                  This is the *auth identity* — distinct from the business ``tenant_id``
                  used in tenant configs / request headers.
        user_id:  Subject identifier (``sub`` claim).
        raw:      Full decoded JWT payload for advanced use cases.
    """

    realm_id: str
    user_id: str
    raw: dict = field(repr=False)


def _extract_realm(payload: dict) -> str:
    """Resolve the Keycloak realm name from JWT payload.

    Priority order:
    1. ``realm`` claim (explicit)
    2. ``tid`` claim
    3. Parse realm name from the issuer URL: ``.../realms/<realm>``

    The fallback to the issuer URL is the expected path for the current
    Keycloak token structure, which does not embed an explicit realm claim.
    """
    issuer: str = payload.get("iss", "")
    realm = (
        payload.get("realm")
        or payload.get("tid")
        or (issuer.rstrip("/").split("/realms/")[-1] if "/realms/" in issuer else None)
    )
    return str(realm).strip() if realm else ""


def get_token_claims(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
) -> TokenClaims:
    """FastAPI dependency — validates the Bearer token and returns verified claims.

    Steps performed:
    1. Extract the raw token string from the ``Authorization: Bearer`` header.
    2. Call ``validate_token()`` to verify signature, audience, issuer, and expiry.
    3. Resolve ``realm_id`` (Keycloak realm) from the decoded claims.
    4. Call ``check_decision()`` for the policy gate (currently hardcoded Allow).
    5. Return a ``TokenClaims`` dataclass with ``realm_id``, ``user_id``, and ``raw``.

    Raises:
        HTTPException 401: Missing, malformed, expired, wrong-audience, or invalid JWT.
        HTTPException 403: Decision API denies the request.
        HTTPException 400: ``realm_id`` or ``user_id`` cannot be resolved from claims.
    """
    token = credentials.credentials.strip()
    # Log a safe token hint (first 20 chars) so developers can correlate log lines
    # with specific requests without exposing the full token.
    token_hint = token[:20] + "..." if len(token) > 20 else token
    logger.info("==> [AUTH] JWT authentication flow started (token hint: %s)", token_hint)

    # --- Step 1/4: Validate JWT signature, audience, issuer and expiry ---
    # Delegates to validate_token() in utils/keycloak.py which:
    #   - fetches / caches the Keycloak JWKS public keys
    #   - verifies the RS256 signature against those keys
    #   - checks audience, issuer, and expiry (with 10-min clock-skew leeway)
    logger.debug("  [1/4] Verifying JWT signature, audience and expiry via Keycloak JWKS...")
    try:
        payload = validate_token(token)
    except ValueError as exc:
        logger.warning("  [1/4] FAILED — Token validation error (hint: %s): %s", token_hint, exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    logger.debug("  [1/4] Token signature valid — sub: %s, azp: %s", payload.get("sub"), payload.get("azp"))

    # --- Step 2/4: Extract realm (auth identity) and user identity from claims ---
    # realm_id is the Keycloak realm name (e.g. eng-sandbox1), parsed from the
    # issuer URL (.../realms/<realm>).  This is the *auth identity* and is
    # separate from the business tenant_id sent in request headers.
    logger.debug("  [2/4] Extracting realm and user identity from validated JWT claims...")
    realm_id = _extract_realm(payload)
    user_id = (
        payload.get("sub")
        or payload.get("user_id")
        or payload.get("uid")
        or ""
    )

    if not realm_id:
        logger.error(
            "realm_id could not be resolved from token claims — sub: %s, iss: %s",
            payload.get("sub"),
            payload.get("iss"),
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="realm_id could not be resolved from token claims",
        )

    if not user_id:
        logger.error("user_id (sub) missing from token — iss: %s", payload.get("iss"))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="user_id (sub) not found in token claims",
        )

    logger.debug("  [2/4] Identity resolved — realm: %s, user: %s", realm_id, user_id)

    # --- Step 3/4: Policy gate via check_decision() ---
    # check_decision() in utils/keycloak.py applies role-based rules from the JWT
    # resource_access.<client_id>.roles claim until the Decision API is live:
    #   em_admin    → Allow
    #   em_executor → Deny
    #   (no role)   → Deny
    # When DECISION_API_URL is set and the Decision API is delivered, this will
    # delegate to a POST /decide call on that service instead.
    logger.debug(
        "  [3/4] Running policy gate — sub: %s, resource: enterprise-memory, action: access...",
        user_id,
    )
    allowed = check_decision(payload, resource="enterprise-memory", action="access")
    if not allowed:
        logger.warning(
            "Access denied by Decision API — sub: %s, realm: %s",
            user_id,
            realm_id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied by policy",
        )

    # --- Step 4/4: Auth flow complete — return verified claims ---
    logger.info(
        "  [4/4] ==> [AUTH] JWT authentication flow complete — realm: %s, user: %s",
        realm_id,
        user_id,
    )
    return TokenClaims(realm_id=realm_id, user_id=user_id, raw=payload)
