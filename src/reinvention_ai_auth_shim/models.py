from dataclasses import dataclass, field


@dataclass
class TokenClaims:
    realm_id: str
    user_id: str
    raw: dict = field(repr=False)


def extract_realm(payload: dict) -> str:
    issuer: str = payload.get("iss", "")
    realm = (
        payload.get("realm")
        or payload.get("tid")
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
    return TokenClaims(realm_id=realm_id, user_id=user_id, raw=payload)