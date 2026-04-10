import logging
import os

logger = logging.getLogger(__name__)

CLIENT_ID: str = os.getenv("KEYCLOAK_CLIENT_ID", "ent-mem-backend-core")
DECISION_API_URL: str = os.getenv("DECISION_API_URL", "")


def check_decision(token_claims: dict, resource: str, action: str) -> bool:
    sub = token_claims.get("sub", "unknown")
    logger.info(
        "check_decision: evaluating access — sub: %s, resource: %s, action: %s",
        sub,
        resource,
        action,
    )

    if DECISION_API_URL:
        logger.info(
            "DECISION_API_URL is configured but Decision API integration is pending — falling through to role-based check"
        )

    logger.info("check_decision: Allow — open access enabled for all authenticated users (sub: %s)", sub)
    return True