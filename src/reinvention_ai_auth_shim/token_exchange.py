import logging
import os

import requests

logger = logging.getLogger(__name__)

KEYCLOAK_URL: str = os.getenv(
    "KEYCLOAK_URL",
    "https://reinventionai-sandbox.accenture.com/keycloak",
)
REALM: str = os.getenv("KEYCLOAK_REALM", "eng-sandbox1")
CLIENT_ID: str = os.getenv("KEYCLOAK_CLIENT_ID", "ent-mem-backend-core")
CLIENT_SECRET: str = os.getenv("KEYCLOAK_CLIENT_SECRET", "")
TOKEN_EXCHANGE_AUDIENCES: set[str] = {
    audience.strip()
    for audience in os.getenv("TOKEN_EXCHANGE_AUDIENCES", "hub-backend-core").split(",")
    if audience.strip()
}
TOKEN_ENDPOINT: str = f"{KEYCLOAK_URL}/realms/{REALM}/protocol/openid-connect/token"


def refresh_settings() -> None:
    global TOKEN_ENDPOINT
    TOKEN_ENDPOINT = f"{KEYCLOAK_URL}/realms/{REALM}/protocol/openid-connect/token"


def exchange_token(subject_token: str, audience: str) -> str:
    refresh_settings()

    if not CLIENT_SECRET:
        raise ValueError(
            "KEYCLOAK_CLIENT_SECRET is not set. Configure it in the environment before calling exchange_token()."
        )

    if audience not in TOKEN_EXCHANGE_AUDIENCES:
        raise ValueError(
            f"Audience '{audience}' is not in the allowed TOKEN_EXCHANGE_AUDIENCES list. "
            f"Allowed: {sorted(TOKEN_EXCHANGE_AUDIENCES)}"
        )

    payload = {
        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "subject_token": subject_token,
        "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
        "requested_token_type": "urn:ietf:params:oauth:token-type:access_token",
        "audience": audience,
    }

    verify_ssl = os.getenv("KEYCLOAK_VERIFY_SSL", "true").lower() != "false"
    try:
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
        logger.info("Token exchange successful — client: %s → audience: %s", CLIENT_ID, audience)
        return new_token
    except requests.exceptions.Timeout:
        logger.error("Timeout during token exchange to audience '%s'", audience)
        raise requests.RequestException("Token exchange timeout") from None
    except requests.exceptions.ConnectionError:
        logger.error("Connection error during token exchange to audience '%s'", audience)
        raise requests.RequestException("Cannot connect to Keycloak for token exchange") from None
    except requests.exceptions.HTTPError:
        raise
    except Exception:
        raise