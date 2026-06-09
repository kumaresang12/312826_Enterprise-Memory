from dataclasses import dataclass, field
from typing import Optional

@dataclass
class TokenClaims:
    realm_id: str
    user_id: str
    tenant_id: Optional[str] = None
    classification_context: Optional[str] = None
    language: Optional[str] = None
    region: Optional[str] = None
    raw: dict = field(repr=False)


def extract_realm(payload: dict) -> str:
    issuer: str = payload.get("iss", "")
    realm = (
        payload.get("realm")
        or (issuer.rstrip("/").split("/realms/")[-1] if "/realms/" in issuer else None)
    )
    return str(realm).strip() if realm else ""


def build_token_claims(payload: dict) -> TokenClaims:
    realm_id = extract_realm(payload)
    user_id = payload.get("sub") or payload.get("user_id") or payload.get("uid") or ""
    if not realm_id:
        raise ValueError("realm_id could not be resolved from token claims")
    if not user_id:
        raise ValueError("user_id (sub) not found in token claims")
    tenant_id = payload.get("tenant_id") or payload.get("tid")
    classification_context = payload.get("classification_context") or payload.get("context")
    language = payload.get("Language") or payload.get("language") or payload.get("lang")
    region = payload.get("region") or payload.get("Region")
    return TokenClaims(realm_id=realm_id, user_id=user_id, tenant_id=tenant_id, classification_context=classification_context, language=language, region=region, raw=payload)