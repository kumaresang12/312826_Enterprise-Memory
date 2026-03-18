# Keycloak JWT Authentication for Enterprise Memory

> **Component**: Enterprise Memory — Authentication
> **Status**: Done
> **Completed**: March 2026
> **Files changed**: `utils/keycloak.py`, `core/auth.py`, `app.py`, `requirements.txt`, `tests/test_keycloak_auth.py`, `tests/conftest.py`

---

## Quick Start — Read This First

> This section is for **any developer calling Enterprise Memory APIs** or **adding a new protected endpoint**. The internal implementation details are in later sections.

### What you need to call any EM endpoint

Every EM endpoint (except `GET /`  (health check)) requires two things:

1. A valid Keycloak Bearer token in the `Authorization` header
2. The token must have, for example, `ent-mem-backend-core` in its `aud` claim and `em_admin` in `resource_access.ent-mem-backend-core.roles`

```
Authorization: Bearer <your_token>
tenant-id: emtenant1
classification-context: sop
language: en
```

### How to get a token (sandbox)

Direct Access Grants are **disabled** on `ent-mem-backend-core` — you cannot exchange credentials directly with that client. The two-step process below works via `canvas-web-core` (which has Direct Access Grants enabled) followed by a token exchange through `hub-backend-core`.

**Step 1 — Get an initial token with your Accenture credentials**

```bash
curl -X POST "https://reinventionai-sandbox.accenture.com/keycloak/realms/eng-sandbox1/protocol/openid-connect/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "grant_type=password" \
  -d "client_id=canvas-web-core" \
  -d "username=<your-accenture-username>" \
  -d "password=<your-accenture-password>" \
  -d "scope=openid email profile roles"
```

Copy the `access_token` from the response.

**Step 2 — Exchange it for an `ent-mem-backend-core` scoped token**

Paste the token from Step 1 as `subject_token`:

```bash
curl -X POST \
  "https://reinventionai-sandbox.accenture.com/keycloak/realms/eng-sandbox1/protocol/openid-connect/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "grant_type=urn:ietf:params:oauth:grant-type:token-exchange" \
  -d "client_id=hub-backend-core" \
  -d "client_secret=<hub-backend-core-client-secret>" \
  -d "subject_token=<access_token from Step 1>" \
  -d "subject_token_type=urn:ietf:params:oauth:token-type:access_token" \
  -d "requested_token_type=urn:ietf:params:oauth:token-type:access_token" \
  -d "audience=ent-mem-backend-core"
```

The resulting token will have `aud` containing `ent-mem-backend-core` and `resource_access.ent-mem-backend-core.roles` containing `em_admin`. This is the token to use in Swagger or Bruno.

### Testing with Swagger UI

1. Start the app: `podman compose up`
2. Open `http://localhost:8000/docs`
3. Click **Authorize** (top right) → paste the token (no `Bearer ` prefix)
4. All protected endpoints are now unlocked

### Adding a new protected endpoint

Just add the dependency parameter — all validation runs automatically:

```python
from src.reinvention_ai_enterprise_memory.core.auth import TokenClaims, get_token_claims

@app.post("/v1/your-endpoint")
async def your_endpoint(
    authorization: TokenClaims = Depends(get_token_claims),
    # ... other params
):
    # authorization.realm_id → Keycloak realm (e.g. eng-sandbox1)
    # authorization.user_id  → JWT sub claim
    # authorization.raw      → full decoded payload
```

No extra code needed. The dependency handles token validation, role checks, and all error responses (401/403/400) automatically.

### What errors you'll see and why

| HTTP | When |
|------|------|
| `401` | Missing, expired, tampered, or wrong-audience token |
| `403` | Token is valid but the user has `em_executor` role or no EM role |
| `400` | Token is valid but realm or user identity cannot be resolved from claims |

### Roles — who can call what, for example:

| Keycloak role | Access |
|---------------|--------|
| `em_admin` | Full access to all endpoints |
| `em_executor` | Denied (reserved for future read-only access) |
| *(no EM role)* | Denied |

Roles are assigned in Keycloak under `ent-mem-backend-core` client → Roles. Ask a Keycloak admin to grant `em_admin` to your user account.

---

## 1. Keycloak Prerequisites

> One-time setup required per environment — ask a Keycloak admin if any of these are missing.

**Required clients** in the `eng-sandbox1` realm, for example:

| Client | Purpose |
|--------|---------|
| `canvas-web-core` | User login — Direct Access Grants must be enabled |
| `hub-backend-core` | Calling service — performs token exchange on behalf of users |
| `ent-mem-backend-core` | Enterprise Memory resource server — confidential client |

**Dedicated scope** — `hub-backend-core-dedicated`:
The `hub-backend-core` client has a dedicated scope with **Full scope allowed** set to `Off`. The EM roles (`em_admin`, `em_executor`) must be explicitly assigned to this scope so they are included in exchanged tokens.

**User role mapping**:
Users must be assigned the `em_admin` client role under `ent-mem-backend-core` to access the API. For example, a typical developer username might have the following client roles assigned:

```
Client                  Role
canvas-backend-core     canvas_project_owner
hub-backend-core        ih_admin
ent-mem-backend-core    em_admin                ← required for EM access
```

---

## 2. Overview

All Enterprise Memory API endpoints are protected by Keycloak-issued JWT Bearer tokens. Each incoming request must carry a valid `Authorization: Bearer <token>` header. The token is validated on every request before any business logic runs.

There are two separate concepts of "tenant identity" in the system — it is important not to confuse them:

| Concept | Source | Example value | Used for |
|---------|--------|---------------|----------|
| `realm_id` | JWT `iss` claim (Keycloak realm) | `eng-sandbox1` | Auth identity — *who issued this token* |
| `tenant_id` | Request header `tenant-id` | `emtenant1` | Business routing — *which data partition to use* |

---

## 3. Authentication Flow (per request)

```
HTTP Request
    │
    ▼
[1/4] validate_token()          ← utils/keycloak.py
      - Fetch JWKS public keys from Keycloak (cached)
      - Check audience == ent-mem-backend-core
      - Verify RS256 signature
      - Check expiry (10-min clock-skew leeway)
      - Check issuer URL
    │
    ▼
[2/4] _extract_realm()          ← core/auth.py
      - Parse realm name from JWT iss URL (.../realms/<realm>)
      - Extract user sub claim
    │
    ▼
[3/4] check_decision()          ← utils/keycloak.py
      - Read resource_access.ent-mem-backend-core.roles from JWT
      - em_admin    → Allow
      - em_executor → Deny
      - no EM role  → Deny
    │
    ▼
[4/4] Return TokenClaims        ← core/auth.py
      - realm_id, user_id, raw payload
      - FastAPI Depends() injects this into the endpoint handler
```

### Example — Call from Integration Hub (or any microservice)

This is the end-to-end flow when Integration Hub (or another internal service) calls an Enterprise Memory endpoint on behalf of a logged-in user.

```
┌─────────────────────┐
│   End User / UI     │
│  (browser / client) │
└────────┬────────────┘
         │ 1. User logs in via canvas-web-core
         │    POST /realms/eng-sandbox1/.../token
         │    grant_type=password, client_id=canvas-web-core
         ▼
┌─────────────────────┐
│      Keycloak       │
│   (eng-sandbox1)    │
└────────┬────────────┘
         │ 2. Returns access_token
         │    aud: canvas-backend-core
         │    sub: <user-id>
         ▼
┌─────────────────────┐
│  Integration Hub    │
│  (hub-backend-core) │
└────────┬────────────┘
         │ 3. Integration Hub needs to call Enterprise Memory
         │    It performs a token exchange (OBO) via Keycloak:
         │    grant_type=token-exchange
         │    client_id=hub-backend-core
         │    audience=ent-mem-backend-core
         │    subject_token=<user's canvas token>
         ▼
┌─────────────────────┐
│      Keycloak       │
└────────┬────────────┘
         │ 4. Returns a new token
         │    aud: ent-mem-backend-core
         │    sub: <same user-id — identity preserved>
         │    resource_access.ent-mem-backend-core.roles: [em_admin]
         ▼
┌──────────────────────────┐
│    Enterprise Memory     │
│  POST /v1/ingestions     │
│  Authorization: Bearer   │
│  <exchanged token>       │
│  tenant-id: emtenant1    │
└────────┬─────────────────┘
         │ 5. get_token_claims() dependency runs:
         │    ✓ Signature valid (RS256 via JWKS)
         │    ✓ Audience == ent-mem-backend-core
         │    ✓ Not expired
         │    ✓ em_admin role found → Allowed
         ▼
    Request proceeds to business logic
```

**Key points for Integration Hub (or any calling service):**
- The service must perform a **token exchange** before calling EM — it cannot pass the raw user token through directly if the audience doesn't include `ent-mem-backend-core`.
- The original user identity (`sub`) is always preserved in the exchanged token — EM always knows who the end user is.
- The calling service needs `hub-backend-core` (or equivalent) client credentials to perform the exchange.
- The `tenant-id` header is always required separately — it is the business routing key and is not derived from the token.

---

## 4. Files and its Functionalities

### `utils/keycloak.py` — Core Keycloak utilities

Three public functions:

#### `validate_token(access_token: str) -> dict`
Validates an incoming RS256 JWT end-to-end.

- Checks the token has three dot-separated segments (basic format guard)
- Reads audience from unverified claims first (safe pre-check before hitting JWKS)
- Resolves the RS256 signing key from the Keycloak JWKS endpoint (`/protocol/openid-connect/certs`)
- JWKS response is **cached** (`@lru_cache`) for the process lifetime — no round-trip on every request. Call `_get_jwks.cache_clear()` after a key rotation.
- Performs full `jwt.decode()` with signature + expiry + audience verification
- Manual issuer check tolerates trailing-slash variants Keycloak sometimes adds
- Raises `ValueError` with a human-readable message on any failure

#### `exchange_token(subject_token: str, audience: str) -> str`
OBO (On-Behalf-Of) token exchange for calling downstream services (e.g. Tools, Connectors).

- Enterprise Memory uses its own `ent-mem-backend-core` client credentials
- Sends the token it *received* as `subject_token` to Keycloak
- Keycloak issues a new token scoped to the target `audience`
- The original user identity (`sub`) is preserved in the exchanged token
- Requires `KEYCLOAK_CLIENT_SECRET` to be set in the environment

Usage:
```python
new_token = exchange_token(received_token, "hub-backend-core")
new_token = exchange_token(received_token, "tools-backend-core")   # any allowed audience
headers = {"Authorization": f"Bearer {new_token}"}
```

#### `check_decision(token_claims: dict, resource: str, action: str) -> bool`
Policy gate — determines whether the token holder may proceed.

Current behaviour (Decision API pending from another team):
- Reads `resource_access.ent-mem-backend-core.roles` from the decoded JWT
- `em_admin` → **Allow** (`True`)
- `em_executor` → **Deny** (`False`)
- No recognised EM role → **Deny** (`False`)

When `DECISION_API_URL` is set and the Decision API is delivered, the commented-out block inside the function can be activated to delegate the decision to `POST {DECISION_API_URL}/decide`.

---

### `core/auth.py` — FastAPI dependency layer

#### `TokenClaims` dataclass
Returned by `get_token_claims()` and injected into endpoint handlers.

```python
@dataclass
class TokenClaims:
    realm_id: str   # Keycloak realm — auth identity (e.g. eng-sandbox1)
    user_id:  str   # JWT sub claim
    raw:      dict  # Full decoded payload
```

> **Note:** `realm_id` is the Keycloak realm name extracted from the JWT `iss` URL. It is **not** the business `tenant_id` used for database/Milvus routing — that comes from the `tenant-id` request header.

#### `get_token_claims()` — FastAPI dependency
Wires the full 4-step flow above as a single `Depends()` call. Every endpoint that declares `authorization: TokenClaims = Depends(get_token_claims)` is automatically protected.

Error responses:
| Scenario | HTTP status |
|----------|-------------|
| Missing or malformed Bearer token | 401 |
| Expired token | 401 |
| Wrong audience | 401 |
| Invalid signature | 401 |
| `realm_id` or `user_id` cannot be resolved | 400 |
| `check_decision()` returns Deny | 403 |

---

### `app.py` — Endpoint wiring

All four protected endpoints declare the dependency parameter as `authorization`:

```python
authorization: TokenClaims = Depends(get_token_claims)
```

Endpoints protected:
- `POST /v1/ingestions`
- `GET  /v1/ingestions/{ingestion_id}`
- `POST /v1/retrieval`
- `POST /v1/projects/init`

`GET /` (health check) is intentionally **not** protected.

---

## 5. Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `KEYCLOAK_URL` | Yes | `https://reinventionai-sandbox.accenture.com/keycloak` | Base URL of the Keycloak server |
| `KEYCLOAK_REALM` | Yes | `eng-sandbox1` | Realm name |
| `KEYCLOAK_CLIENT_ID` | Yes | `ent-mem-backend-core` | Client ID for Enterprise Memory |
| `KEYCLOAK_CLIENT_SECRET` | Required for token exchange | — | Client secret (never hardcode) |
| `TOKEN_EXCHANGE_AUDIENCES` | No | `hub-backend-core` | Comma-separated whitelist of service client IDs that EM may exchange tokens for |
| `KEYCLOAK_VERIFY_SSL` | No | `true` | Set to `false` for local HTTP Keycloak only |
| `DECISION_API_URL` | No | `` (empty) | Decision API base URL — leave empty until the API is live |

---

## 6. JWT Library

| | PyJWT |
|---|---|
| Package | `PyJWT[crypto]>=2.8.0` |
| Maintenance | Actively maintained |