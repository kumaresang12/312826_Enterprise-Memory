"""LLM client targeting the deployed LiteLLM proxy.

Follows the same calling convention as EM's LiteLLMEmbeddingService:
  - proxy_url / LITELLM_PROXY_URL  (no trailing slash)
  - api_key   / LITELLM_API_KEY    (sent as x-litellm-api-key header)
  - team_id   / LITELLM_TEAM_ID    (sent as team-id header for tenant isolation)
  - endpoint  : {proxy_url}/chat/completions
"""

import logging

import requests

from config import LITELLM_API_KEY, LITELLM_LLM_MODEL, LITELLM_PROXY_URL, LITELLM_TEAM_ID

log = logging.getLogger(__name__)


def call_llm(
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: float = 0.0,
    max_tokens: int = 800,
    api_key: str = "",
    team_id: str = "",
) -> str:
    """Call the LiteLLM proxy chat completions endpoint.

    Returns the assistant message content as a string.
    Raises requests.HTTPError on non-2xx responses.
    """
    key = api_key or LITELLM_API_KEY
    tid = team_id or LITELLM_TEAM_ID

    headers: dict[str, str] = {
        "Content-Type": "application/json",
        "accept": "application/json",
    }
    if key:
        headers["x-litellm-api-key"] = key
    if tid:
        headers["team-id"] = tid

    url = f"{LITELLM_PROXY_URL.rstrip('/')}/chat/completions"

    log.debug("LLM request -> %s model=%s", url, LITELLM_LLM_MODEL)

    resp = requests.post(
        url,
        headers=headers,
        json={
            "model": LITELLM_LLM_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        },
        timeout=60,
    )
    resp.raise_for_status()

    data = resp.json()
    choices = data.get("choices")
    if not choices:
        raise ValueError(f"LLM returned no choices: {data}")
    return choices[0]["message"]["content"].strip()
