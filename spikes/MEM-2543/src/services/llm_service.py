"""HTTP client for LLM completions via OpenAI-compatible endpoint.

Same HTTP pattern as embedding_service.py — direct POST to OpenAI or LiteLLM proxy,
no Python SDK dependency.
"""

import json
import logging
import time

import requests

from src.configuration.config import API_BASE_URL, API_KEY, LLM_MODEL

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
RETRY_DELAYS = [2, 4, 8]


def complete(
    messages: list[dict[str, str]],
    model: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 4096,
    json_mode: bool = False,
) -> str:
    """Send chat completion request to LiteLLM proxy.

    Args:
        messages: Chat messages in OpenAI format [{"role": "...", "content": "..."}].
        model: Model alias (default: bedrock-claude from config).
        temperature: Sampling temperature.
        max_tokens: Max response tokens.
        json_mode: If True, set response_format to json_object for reliable JSON output.

    Returns:
        Response content string.
    """
    model = model or LLM_MODEL
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}",
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    for attempt in range(MAX_RETRIES):
        try:
            response = requests.post(
                f"{API_BASE_URL}/v1/chat/completions",
                json=payload,
                headers=headers,
                timeout=120,
            )
            response.raise_for_status()
            result = response.json()

            content = result["choices"][0]["message"]["content"]
            logger.debug(
                "LLM completion: model=%s tokens=%s",
                model,
                result.get("usage", {}).get("total_tokens", "?"),
            )
            return content
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            if attempt < MAX_RETRIES - 1:
                delay = RETRY_DELAYS[attempt]
                logger.warning(
                    "LLM call attempt %d/%d failed (%s), retrying in %ds",
                    attempt + 1,
                    MAX_RETRIES,
                    type(e).__name__,
                    delay,
                )
                time.sleep(delay)
                continue
            logger.error("LLM call failed after %d attempts: %s", MAX_RETRIES, e)
            raise


def complete_json(
    messages: list[dict[str, str]],
    model: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 4096,
) -> dict:
    """Send chat completion and parse response as JSON.

    Uses json_mode for reliable structured output.

    Returns:
        Parsed JSON dict.
    """
    text = complete(
        messages=messages,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        json_mode=True,
    )

    # Strip markdown code fences if present
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        # Remove first and last lines (```json and ```)
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines)

    return json.loads(text)
