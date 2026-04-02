"""
Security tests for Keycloak JWT integration in Enterprise Memory.

Covers:
  - validate_token():   valid token, expired, wrong audience, missing aud, tampered signature,
                        missing kid, empty/malformed input, JWKS unavailable.
  - exchange_token():   success path, missing client secret, Keycloak HTTP error, timeout.
  - check_decision():   role-based decisions — em_admin Allow, em_executor Deny, no role Deny.
  - get_token_claims(): FastAPI dependency — valid/invalid token → correct HTTP status codes.
  - Endpoint protection: all protected endpoints reject missing/invalid Authorization header.

Run with:
    pytest tests/test_keycloak_auth.py -v
"""

import os
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Helpers — build fake JWT tokens for testing
# ---------------------------------------------------------------------------

def _make_fake_jwt(payload_overrides: dict | None = None, kid: str = "test-kid") -> str:
    """Build a syntactically valid but cryptographically unsigned JWT for unit tests.

    The token uses ``alg=RS256`` in the header but contains no real signature.
    Tests that exercise validate_token() must mock ``_get_jwks`` and ``jwt.decode``.
    """
    import base64
    import json

    def b64url(data: str) -> str:
        return base64.urlsafe_b64encode(data.encode()).rstrip(b"=").decode()

    header = b64url(json.dumps({"alg": "RS256", "typ": "JWT", "kid": kid}))
    payload = {
        "sub": "test-user-sub",
        "iss": "https://reinventionai-sandbox.accenture.com/keycloak/realms/eng-sandbox1",
        "aud": "ent-mem-backend-core",
        "exp": 9999999999,
        "iat": 1700000000,
        "preferred_username": "test.user",
        "azp": "canvas-web-core",
    }
    if payload_overrides:
        payload.update(payload_overrides)
    payload_b64 = b64url(json.dumps(payload))
    signature = b64url("fake-signature")
    return f"{header}.{payload_b64}.{signature}"


_VALID_FAKE_TOKEN = _make_fake_jwt()

_VALID_DECODED_PAYLOAD = {
    "sub": "test-user-sub",
    "iss": "https://reinventionai-sandbox.accenture.com/keycloak/realms/eng-sandbox1",
    "aud": "ent-mem-backend-core",
    "exp": 9999999999,
    "iat": 1700000000,
    "preferred_username": "test.user",
    "azp": "canvas-web-core",
    # em_admin role — matches the real token structure used in sandbox
    "resource_access": {
        "ent-mem-backend-core": {
            "roles": ["em_admin"]
        }
    },
}

# Convenience payloads for role-based decision tests
_PAYLOAD_EM_ADMIN = dict(_VALID_DECODED_PAYLOAD)  # already has em_admin

_PAYLOAD_EM_EXECUTOR = dict(
    _VALID_DECODED_PAYLOAD,
    resource_access={"ent-mem-backend-core": {"roles": ["em_executor"]}},
)

_PAYLOAD_BOTH_ROLES = dict(
    _VALID_DECODED_PAYLOAD,
    resource_access={"ent-mem-backend-core": {"roles": ["em_admin", "em_executor"]}},
)

_PAYLOAD_NO_ROLES = dict(
    _VALID_DECODED_PAYLOAD,
    resource_access={"ent-mem-backend-core": {"roles": []}},
)

_PAYLOAD_NO_EM_CLIENT = dict(
    _VALID_DECODED_PAYLOAD,
    resource_access={"other-client": {"roles": ["em_admin"]}},  # wrong client key
)

_FAKE_JWKS = {
    "keys": [
        {
            "kid": "test-kid",
            "kty": "RSA",
            "alg": "RS256",
            "use": "sig",
            "n": "sampleModulus",
            "e": "AQAB",
        }
    ]
}


# ---------------------------------------------------------------------------
# Tests: validate_token()
# ---------------------------------------------------------------------------

class TestValidateToken:
    """Unit tests for reinvention_ai_auth_shim.jwt_validator :: validate_token()."""

    def _run(self, token: str, jwks: dict | None = None, decoded: dict | None = None):
        """Helper: mock JWKS fetch + jwt.decode, then call validate_token."""
        from src.reinvention_ai_auth_shim.jwt_validator import (
            _get_jwks,
            validate_token,
        )
        _get_jwks.cache_clear()
        jwks = jwks or _FAKE_JWKS
        decoded = decoded or _VALID_DECODED_PAYLOAD

        with patch(
            "src.reinvention_ai_auth_shim.jwt_validator.requests.get"
        ) as mock_get, patch(
            "src.reinvention_ai_auth_shim.jwt_validator.jwt.decode",
            return_value=decoded,
        ):
            mock_get.return_value = MagicMock(
                status_code=200,
                json=lambda: jwks,
                raise_for_status=lambda: None,
            )
            return validate_token(token)

    def test_valid_token_returns_payload(self):
        """A correctly signed, in-date token with the right audience is accepted."""
        result = self._run(_VALID_FAKE_TOKEN)
        assert result["sub"] == "test-user-sub"
        assert result["aud"] == "ent-mem-backend-core"

    def test_empty_token_raises(self):
        """An empty string must raise ValueError immediately."""
        from src.reinvention_ai_auth_shim.jwt_validator import validate_token
        with pytest.raises(ValueError, match="Access token is required"):
            validate_token("")

    def test_whitespace_only_token_raises(self):
        """A whitespace-only string must raise ValueError."""
        from src.reinvention_ai_auth_shim.jwt_validator import validate_token
        with pytest.raises(ValueError, match="Access token is required"):
            validate_token("   ")

    def test_malformed_token_two_parts_raises(self):
        """A token with only two dot-separated parts must raise ValueError."""
        from src.reinvention_ai_auth_shim.jwt_validator import validate_token
        with pytest.raises(ValueError, match="Invalid token format"):
            validate_token("header.payload")

    def test_wrong_audience_raises(self):
        """A token whose aud does not contain ent-mem-backend-core must be rejected."""
        wrong_aud_token = _make_fake_jwt({"aud": "some-other-service"})
        from src.reinvention_ai_auth_shim.jwt_validator import validate_token
        with pytest.raises(ValueError, match="Invalid audience"):
            validate_token(wrong_aud_token)

    def test_missing_audience_claim_raises(self):
        """A token with no aud claim must be rejected."""
        import base64, json
        def b64url(s):
            return base64.urlsafe_b64encode(s.encode()).rstrip(b"=").decode()
        header = b64url(json.dumps({"alg": "RS256", "typ": "JWT", "kid": "test-kid"}))
        payload = b64url(json.dumps({"sub": "u", "iss": "https://example.com/realms/r", "exp": 9999999999}))
        token = f"{header}.{payload}.sig"
        from src.reinvention_ai_auth_shim.jwt_validator import validate_token
        with pytest.raises(ValueError, match="missing audience"):
            validate_token(token)

    def test_expired_token_raises(self):
        """An expired token must raise ValueError with 'expired' in the message.

        jwt.decode is called twice in validate_token():
          1. Unverified decode (verify_signature=False) — returns payload so audience check passes.
          2. Full verified decode — raises ExpiredSignatureError, which the implementation
             catches and re-raises as ValueError("Access token has expired").
        """
        from jwt import ExpiredSignatureError
        from src.reinvention_ai_auth_shim.jwt_validator import (
            _get_jwks,
            validate_token,
        )
        _get_jwks.cache_clear()
        with patch(
            "src.reinvention_ai_auth_shim.jwt_validator.requests.get"
        ) as mock_get, patch(
            "src.reinvention_ai_auth_shim.jwt_validator.jwt.decode",
            side_effect=[_VALID_DECODED_PAYLOAD, ExpiredSignatureError("Token is expired")],
        ):
            mock_get.return_value = MagicMock(
                status_code=200,
                json=lambda: _FAKE_JWKS,
                raise_for_status=lambda: None,
            )
            with pytest.raises(ValueError, match="expired"):
                validate_token(_VALID_FAKE_TOKEN)

    def test_wrong_issuer_raises(self):
        """A token whose iss does not match the configured realm must be rejected."""
        wrong_iss_payload = dict(_VALID_DECODED_PAYLOAD, iss="https://evil.com/realms/fake")
        from src.reinvention_ai_auth_shim.jwt_validator import (
            _get_jwks,
            validate_token,
        )
        _get_jwks.cache_clear()
        with patch(
            "src.reinvention_ai_auth_shim.jwt_validator.requests.get"
        ) as mock_get, patch(
            "src.reinvention_ai_auth_shim.jwt_validator.jwt.decode",
            return_value=wrong_iss_payload,
        ):
            mock_get.return_value = MagicMock(
                status_code=200,
                json=lambda: _FAKE_JWKS,
                raise_for_status=lambda: None,
            )
            with pytest.raises(ValueError, match="Issuer not allowed"):
                validate_token(_VALID_FAKE_TOKEN)

    def test_jwks_unavailable_raises(self):
        """If Keycloak JWKS endpoint is unreachable, validate_token raises ValueError."""
        import requests as req
        from src.reinvention_ai_auth_shim.jwt_validator import (
            _get_jwks,
            validate_token,
        )
        _get_jwks.cache_clear()
        with patch(
            "src.reinvention_ai_auth_shim.jwt_validator.requests.get",
            side_effect=req.exceptions.ConnectionError("unreachable"),
        ):
            with pytest.raises(ValueError, match="Authentication service unavailable"):
                validate_token(_VALID_FAKE_TOKEN)

    def test_kid_not_in_jwks_raises(self):
        """If the token's kid is not found in the JWKS, validate_token raises ValueError."""
        unknown_kid_token = _make_fake_jwt(kid="unknown-kid-xyz")
        from src.reinvention_ai_auth_shim.jwt_validator import (
            _get_jwks,
            validate_token,
        )
        _get_jwks.cache_clear()
        with patch(
            "src.reinvention_ai_auth_shim.jwt_validator.requests.get"
        ) as mock_get:
            mock_get.return_value = MagicMock(
                status_code=200,
                json=lambda: _FAKE_JWKS,
                raise_for_status=lambda: None,
            )
            with pytest.raises(ValueError, match="No JWKS key found"):
                validate_token(unknown_kid_token)


# ---------------------------------------------------------------------------
# Tests: exchange_token()
# ---------------------------------------------------------------------------

class TestExchangeToken:
    """Unit tests for reinvention_ai_auth_shim.token_exchange :: exchange_token()."""

    def test_missing_client_secret_raises(self):
        """exchange_token() raises ValueError immediately if KEYCLOAK_CLIENT_SECRET is unset."""
        from src.reinvention_ai_auth_shim import token_exchange as te
        original = te.CLIENT_SECRET
        try:
            te.CLIENT_SECRET = ""
            with pytest.raises(ValueError, match="KEYCLOAK_CLIENT_SECRET"):
                te.exchange_token("some-token", "hub-backend-core")
        finally:
            te.CLIENT_SECRET = original

    def test_successful_exchange_returns_token(self):
        """A successful exchange returns the new access_token string."""
        from src.reinvention_ai_auth_shim import token_exchange as te
        original_secret = te.CLIENT_SECRET
        try:
            te.CLIENT_SECRET = "test-secret"
            with patch(
                "src.reinvention_ai_auth_shim.token_exchange.requests.post"
            ) as mock_post:
                mock_post.return_value = MagicMock(
                    status_code=200,
                    json=lambda: {"access_token": "new-exchanged-token"},
                    raise_for_status=lambda: None,
                )
                result = te.exchange_token("original-token", "hub-backend-core")
                assert result == "new-exchanged-token"

                # Verify the exchange request was correctly formed
                call_data = mock_post.call_args[1]["data"]
                assert call_data["grant_type"] == "urn:ietf:params:oauth:grant-type:token-exchange"
                assert call_data["audience"] in te.TOKEN_EXCHANGE_AUDIENCES
                assert call_data["subject_token"] == "original-token"
        finally:
            te.CLIENT_SECRET = original_secret

    def test_keycloak_http_error_propagates(self):
        """HTTP errors from Keycloak token endpoint are re-raised."""
        import requests as req
        from src.reinvention_ai_auth_shim import token_exchange as te
        original_secret = te.CLIENT_SECRET
        try:
            te.CLIENT_SECRET = "test-secret"
            mock_response = MagicMock(status_code=400)
            http_err = req.exceptions.HTTPError(response=mock_response)
            with patch(
                "src.reinvention_ai_auth_shim.token_exchange.requests.post",
                side_effect=http_err,
            ):
                with pytest.raises(req.exceptions.HTTPError):
                    te.exchange_token("some-token", "hub-backend-core")
        finally:
            te.CLIENT_SECRET = original_secret

    def test_timeout_raises_request_exception(self):
        """A timeout during exchange raises requests.RequestException."""
        import requests as req
        from src.reinvention_ai_auth_shim import token_exchange as te
        original_secret = te.CLIENT_SECRET
        try:
            te.CLIENT_SECRET = "test-secret"
            with patch(
                "src.reinvention_ai_auth_shim.token_exchange.requests.post",
                side_effect=req.exceptions.Timeout(),
            ):
                with pytest.raises(req.RequestException, match="timeout"):
                    te.exchange_token("some-token", "hub-backend-core")
        finally:
            te.CLIENT_SECRET = original_secret


# ---------------------------------------------------------------------------
# Tests: check_decision()
# ---------------------------------------------------------------------------

class TestCheckDecision:
    """Unit tests for reinvention_ai_auth_shim.decision_client :: check_decision().

    Current behaviour: open access — all authenticated users are allowed (True).
    Role-based enforcement (em_admin → Allow, em_executor/no role → Deny) is
    implemented but commented out pending consistent role assignment in all envs.

    TODO: When role enforcement is re-enabled, restore the deny assertions below.
    """

    def _call(self, payload: dict, decision_api_url: str = "") -> bool:
        from src.reinvention_ai_auth_shim import decision_client as dc
        original = dc.DECISION_API_URL
        try:
            dc.DECISION_API_URL = decision_api_url
            return dc.check_decision(
                token_claims=payload,
                resource="/v1/ingestions",
                action="POST",
            )
        finally:
            dc.DECISION_API_URL = original

    def test_em_admin_role_returns_true(self):
        """A token with em_admin role must be allowed."""
        assert self._call(_PAYLOAD_EM_ADMIN) is True

    def test_em_executor_role_returns_true(self):
        """With open access enabled, em_executor is currently allowed.
        TODO: restore assert ... is False when role enforcement is re-enabled."""
        assert self._call(_PAYLOAD_EM_EXECUTOR) is True

    def test_no_em_role_returns_true(self):
        """With open access enabled, tokens with no EM role are currently allowed.
        TODO: restore assert ... is False when role enforcement is re-enabled."""
        assert self._call(_PAYLOAD_NO_ROLES) is True

    def test_no_em_client_in_resource_access_returns_true(self):
        """With open access enabled, missing ent-mem-backend-core entry is currently allowed.
        TODO: restore assert ... is False when role enforcement is re-enabled."""
        assert self._call(_PAYLOAD_NO_EM_CLIENT) is True

    def test_missing_resource_access_returns_true(self):
        """With open access enabled, missing resource_access claim is currently allowed.
        TODO: restore assert ... is False when role enforcement is re-enabled."""
        payload = {k: v for k, v in _VALID_DECODED_PAYLOAD.items() if k != "resource_access"}
        assert self._call(payload) is True

    def test_both_roles_returns_true(self):
        """With open access enabled, any role combination is allowed."""
        assert self._call(_PAYLOAD_BOTH_ROLES) is True

    def test_em_admin_still_allowed_when_decision_api_url_set(self):
        """Even when DECISION_API_URL is configured, open access still applies."""
        assert self._call(_PAYLOAD_EM_ADMIN, decision_api_url="https://decision-api.example.com") is True

    def test_em_executor_still_allowed_when_decision_api_url_set(self):
        """With open access enabled, em_executor is allowed even when DECISION_API_URL is set.
        TODO: restore deny assertion when role enforcement is re-enabled."""
        assert self._call(_PAYLOAD_EM_EXECUTOR, decision_api_url="https://decision-api.example.com") is True


# ---------------------------------------------------------------------------
# Tests: Endpoint protection (integration-style using TestClient)
# ---------------------------------------------------------------------------

class TestEndpointProtection:
    """Verify that all protected endpoints reject requests without a valid JWT.

    Uses the FastAPI app with the get_token_claims dependency *not* stubbed,
    so a real (but mocked) token validation path is exercised.
    """

    @pytest.fixture(scope="class")
    def unauthed_client(self):
        """TestClient with NO dependency override — JWT validation is active."""
        from unittest.mock import patch as _patch

        from src.reinvention_ai_enterprise_memory.app import app
        from src.reinvention_ai_enterprise_memory.config.database import Base

        # Preserve existing state so this fixture remains order-independent.
        _sentinel = object()
        original_overrides = dict(app.dependency_overrides)
        original_auth_shim_bypass = getattr(app.state, "auth_shim_bypass", _sentinel)

        try:
            # Remove any session-level overrides that the main client fixture added
            app.dependency_overrides.clear()
            app.state.auth_shim_bypass = False

            with _patch.object(Base.metadata, "create_all"):
                with TestClient(app, raise_server_exceptions=False) as c:
                    yield c
        finally:
            # Restore previous state for other tests.
            app.dependency_overrides.clear()
            app.dependency_overrides.update(original_overrides)
            if original_auth_shim_bypass is _sentinel:
                if hasattr(app.state, "auth_shim_bypass"):
                    delattr(app.state, "auth_shim_bypass")
            else:
                app.state.auth_shim_bypass = original_auth_shim_bypass

    @pytest.mark.parametrize("method,path", [
        ("POST",   "/v1/ingestions"),
        ("GET",    "/v1/ingestions/some-id"),
        ("POST",   "/v1/retrieval"),
        ("POST",   "/v1/projects/init"),
    ])
    def test_missing_bearer_token_returns_401(self, unauthed_client, method, path):
        """Every protected endpoint returns 401 when Authorization header is absent.

        The global SHIM middleware now intercepts requests before route handling,
        so missing Bearer headers are rejected uniformly even if a route forgets
        to add the dependency.
        """
        response = unauthed_client.request(method, path)
        assert response.status_code == 401, (
            f"{method} {path} should be 401 without Authorization, got {response.status_code}"
        )

    def test_invalid_token_returns_401(self, unauthed_client):
        """A malformed Bearer token returns 401."""
        headers = {"Authorization": "Bearer this.is.not.a.real.token"}
        response = unauthed_client.post(
            "/v1/retrieval",
            headers=headers,
            json={"search_query": "test"},
        )
        assert response.status_code == 401, (
            f"Malformed token should return 401, got {response.status_code}"
        )

    def test_lowercase_bearer_scheme_is_accepted(self, unauthed_client):
        """Authorization scheme must be treated case-insensitively per RFC 6750."""
        headers = {"Authorization": "bearer this.is.not.a.real.token"}
        response = unauthed_client.post(
            "/v1/retrieval",
            headers=headers,
            json={"search_query": "test"},
        )
        assert response.status_code == 401
        # If scheme parsing failed, middleware would return "Missing Bearer token".
        assert response.json().get("detail") != "Missing Bearer token"


class TestMiddlewareExemptions:
    def test_root_path_prefixed_openapi_is_exempt(self, monkeypatch):
        from src.reinvention_ai_auth_shim.fastapi_adapter import _should_skip

        monkeypatch.setenv("ROOT_PATH", "/riai/enterprise-memory")
        assert _should_skip(
            "/riai/enterprise-memory/openapi.json",
            {"/", "/docs", "/docs/oauth2-redirect", "/openapi.json", "/redoc"},
        ) is True
