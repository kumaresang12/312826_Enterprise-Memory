from dataclasses import dataclass, field
from typing import Optional


@dataclass
class TokenClaims:
    realm_id: str
    user_id: str
    raw: dict = field(repr=False)
    # Token classification_context: Access-level control (e.g. confidential, restricted, allowed).
    # Classifies the security/access level of the token.
    # Distinct from header classification_context which is business/document type (sop, arc, mmd).
    classification_context: Optional[str] = None
    region: Optional[str] = None
    roles: dict[str, list[str]] = field(default_factory=dict)


def extract_realm(payload: dict) -> str:
    issuer: str = payload.get("iss", "")
    realm = (
        payload.get("realm")
        or payload.get("tid")
        or payload.get("tenant_id")
        or (issuer.rstrip("/").split("/realms/")[-1] if "/realms/" in issuer else None)
    )
    return str(realm).strip() if realm else ""


def extract_resource_roles(payload: dict) -> dict[str, list[str]]:
    resource_access = payload.get("resource_access")
    if not isinstance(resource_access, dict) or not resource_access:
        return {}

    resource_roles: dict[str, list[str]] = {}
    for resource_name, entry in resource_access.items():
        if not isinstance(resource_name, str) or not isinstance(entry, dict):
            continue

        roles = entry.get("roles")
        if not isinstance(roles, list):
            continue

        normalized_roles = [str(role) for role in roles if str(role).strip()]
        if normalized_roles:
            resource_roles[resource_name] = normalized_roles

    return resource_roles


def build_token_claims(payload: dict) -> TokenClaims:
    realm_id = extract_realm(payload)
    user_id = payload.get("sub") or payload.get("user_id") or payload.get("uid") or ""
    if not realm_id:
        raise ValueError("realm_id could not be resolved from token claims")
    if not user_id:
        raise ValueError("user_id (sub) not found in token claims")
    # Extract token classification_context: access-level control (e.g. confidential, restricted).
    # This is NOT the document-type classification used for app routing (sop/arc/mmd).
    classification_context = payload.get("classification_context") or payload.get("context")
    region = payload.get("region") or payload.get("Region")
    roles = extract_resource_roles(payload)
    return TokenClaims(
        realm_id=realm_id,
        user_id=user_id,
        classification_context=classification_context,
        region=region,
        roles=roles,
        raw=payload,
    )