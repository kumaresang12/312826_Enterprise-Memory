"""Shared LLM HTTP client for OpenAI-compatible APIs."""

import requests

from config import LLM_API_KEY, LLM_API_URL, LLM_MODEL


def call_llm(
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: float = 0.0,
    max_tokens: int = 800,
    api_key: str = "",
) -> str:
    """Call an OpenAI-compatible chat completions endpoint.

    Returns the assistant message content as a string.
    """
    key = api_key or LLM_API_KEY
    resp = requests.post(
        f"{LLM_API_URL}/v1/chat/completions",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
        json={
            "model": LLM_MODEL,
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
