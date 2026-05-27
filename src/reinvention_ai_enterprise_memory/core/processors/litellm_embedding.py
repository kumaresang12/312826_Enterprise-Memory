"""
LiteLLM Embedding Service
Generates embeddings using LiteLLM Proxy via HTTP requests (no SDK dependency)
"""

import os
import logging
import warnings
import requests
from typing import List, Optional

logger = logging.getLogger(__name__)


class LiteLLMEmbeddingService:
    """Service for generating embeddings via LiteLLM Proxy"""
    
    def __init__(
        self,
        proxy_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        team_id: Optional[str] = None,
        embedding_dimensions: Optional[int] = None,
        embedding_batch_size: Optional[int] = None,
        embedding_max_text_chars: Optional[int] = None,
        embedding_request_connect_timeout: Optional[int] = None,
        embedding_request_read_timeout: Optional[int] = None,
        embedding_request_timeout_retries: Optional[int] = None,
        llm_request_timeout: Optional[int] = None,
    ):
        """
        Initialize LiteLLM Embedding Service
        
        Args:
            proxy_url: LiteLLM proxy URL (preferred via argument or LITELLM_PROXY_URL env var)
            api_key: API key for proxy (optional)
            model: Embedding model to use (preferred via argument or LITELLM_EMBEDDING_MODEL env var)
            team_id: Tenant-specific team ID for LiteLLM isolation (optional)
            embedding_dimensions: Desired embedding vector size. If omitted, resolves from
                EMBEDDING_DIMENSIONS or LITELLM_EMBEDDING_DIMENSIONS env vars.
            embedding_batch_size: Max texts per embedding request (tenant-level)
            embedding_max_text_chars: Max chars per text before truncation (tenant-level)
            embedding_request_connect_timeout: Embedding connect timeout in seconds (tenant-level).
                Recommended range: 10-30s depending on network latency and proxy placement.
            embedding_request_read_timeout: Embedding read timeout in seconds (tenant-level).
                Recommended range: 60-180s depending on batch size/model latency.
            embedding_request_timeout_retries: Embedding timeout retries (tenant-level)
            llm_request_timeout: LLM completion timeout in seconds (tenant-level)
        """
        self.proxy_url = proxy_url or os.getenv("LITELLM_PROXY_URL")
        if not self.proxy_url:
            warnings.warn(
                "LiteLLMEmbeddingService initialized without proxy_url; this is deprecated and will "
                "be required in a future release. Set proxy_url or LITELLM_PROXY_URL.",
                DeprecationWarning,
                stacklevel=2,
            )

        self.api_key = api_key or os.getenv("LITELLM_API_KEY")
        self.model = model or os.getenv("LITELLM_EMBEDDING_MODEL")
        self._explicit_embedding_dimensions = embedding_dimensions is not None
        self.embedding_dimensions = self._resolve_embedding_dimensions(embedding_dimensions)
        if not self.model:
            warnings.warn(
                "LiteLLMEmbeddingService initialized without model; this is deprecated and will "
                "be required for embedding calls in a future release. "
                "Set model or LITELLM_EMBEDDING_MODEL. generate_embeddings() will raise "
                "before making any HTTP request if model is missing.",
                DeprecationWarning,
                stacklevel=2,
            )

        self.team_id = team_id
        # Tracks whether the provider rejected input_type. Once set to True for
        # this service instance, input_type is omitted from all subsequent requests.
        # Temporary approach until LiteLLM supports dropping unsupported provider params.
        self._input_type_unsupported = False
        # Some providers reject dimension override. If that happens once, stop sending it.
        self._embedding_dimensions_unsupported = False
        self.embedding_batch_size = self._resolve_int_setting(
            embedding_batch_size,
            setting_name="embedding_batch_size",
            default_value=128,
            min_value=1,
        )
        self.embedding_max_text_chars = self._resolve_int_setting(
            embedding_max_text_chars,
            setting_name="embedding_max_text_chars",
            default_value=20000,
            min_value=1,
        )
        self.embedding_request_connect_timeout = self._resolve_int_setting(
            embedding_request_connect_timeout,
            setting_name="embedding_request_connect_timeout",
            default_value=10,
            min_value=1,
        )
        self.embedding_request_read_timeout = self._resolve_int_setting(
            embedding_request_read_timeout,
            setting_name="embedding_request_read_timeout",
            default_value=120,
            min_value=1,
        )
        self.embedding_request_timeout_retries = self._resolve_int_setting(
            embedding_request_timeout_retries,
            setting_name="embedding_request_timeout_retries",
            default_value=2,
            min_value=0,
        )
        self.llm_request_timeout = self._resolve_int_setting(
            llm_request_timeout,
            setting_name="llm_request_timeout",
            default_value=60,
            min_value=1,
        )
        
        # Ensure proxy URL doesn't have trailing slash
        if self.proxy_url:
            self.proxy_url = self.proxy_url.rstrip('/')
        
        logger.debug(f"LiteLLMEmbeddingService init - api_key provided: {bool(api_key)}, fallback used: {api_key is None}, final api_key exists: {bool(self.api_key)}")
        
        log_msg = f"Initialized LiteLLM Embedding Service with proxy: {self.proxy_url}, model: {self.model}"
        if team_id:
            log_msg += f", team_id: {team_id}, using team-specific credentials"
        else:
            log_msg += ", NO team_id specified"
        logger.info(log_msg)

        # Usage snapshots populated after successful provider calls.
        self.last_llm_usage: dict[str, int | float | str] | None = None
        self.last_embedding_usage: dict[str, int | float | str] | None = None
        self.llm_usage_history: list[dict[str, int | float | str]] = []

    def _resolve_int_setting(
        self,
        value: Optional[int],
        setting_name: str,
        default_value: int,
        min_value: int = 1,
    ) -> int:
        if value is None:
            return default_value

        try:
            parsed = int(value)
        except ValueError:
            raise ValueError(f"{setting_name} must be an integer, got {value}")

        if parsed < min_value:
            raise ValueError(
                f"{setting_name} must be >= {min_value}, got {value}"
            )

        return parsed

    def _ensure_embedding_runtime_config(self) -> None:
        if not self.proxy_url:
            raise ValueError(
                "LITELLM proxy URL is required for embedding requests. "
                "Set proxy_url or LITELLM_PROXY_URL."
            )
        if not self.model:
            raise ValueError(
                "Embedding model is required for embedding requests. "
                "Set model or LITELLM_EMBEDDING_MODEL. "
                "This check runs before any embedding HTTP request is sent."
            )

    def _ensure_llm_runtime_config(self) -> None:
        if not self.proxy_url:
            raise ValueError(
                "LITELLM proxy URL is required for LLM requests. "
                "Set proxy_url or LITELLM_PROXY_URL."
            )

    def _resolve_embedding_dimensions(self, value: Optional[int]) -> int:
        if value is not None:
            return self._resolve_int_setting(
                value,
                setting_name="embedding_dimensions",
                default_value=1024,
                min_value=1,
            )

        env_value = os.getenv("EMBEDDING_DIMENSIONS") or os.getenv("LITELLM_EMBEDDING_DIMENSIONS")
        if env_value is not None:
            return self._resolve_int_setting(
                env_value,
                setting_name="embedding_dimensions",
                default_value=1024,
                min_value=1,
            )

        return 1024

    @staticmethod
    def _safe_int(value: object, default: int = 0) -> int:
        try:
            if value is None:
                return default
            return int(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _safe_float(value: object, default: float = 0.0) -> float:
        try:
            if value is None:
                return default
            return float(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _first_positive_float(*values: object) -> float:
        for value in values:
            parsed = LiteLLMEmbeddingService._safe_float(value, 0.0)
            if parsed > 0:
                return parsed
        return 0.0

    def _extract_usage_metrics(
        self,
        result: dict,
        response_headers: dict[str, str] | None = None,
    ) -> dict[str, int | float]:
        usage = result.get("usage") or {}
        if not isinstance(usage, dict):
            usage = {}

        prompt_tokens = self._safe_int(usage.get("prompt_tokens"), 0)
        completion_tokens = self._safe_int(usage.get("completion_tokens"), 0)
        total_tokens = self._safe_int(usage.get("total_tokens"), 0)

        if total_tokens == 0:
            total_tokens = prompt_tokens + completion_tokens

        headers = {k.lower(): v for k, v in (response_headers or {}).items()}

        prompt_cost_usd = self._first_positive_float(
            usage.get("prompt_cost"),
            usage.get("prompt_cost_usd"),
            result.get("prompt_cost"),
            result.get("prompt_cost_usd"),
        )
        completion_cost_usd = self._first_positive_float(
            usage.get("completion_cost"),
            usage.get("completion_cost_usd"),
            result.get("completion_cost"),
            result.get("completion_cost_usd"),
        )
        total_cost_usd = self._first_positive_float(
            usage.get("total_cost"),
            usage.get("cost"),
            usage.get("response_cost"),
            usage.get("total_cost_usd"),
            result.get("total_cost"),
            result.get("cost"),
            result.get("response_cost"),
            result.get("_response_cost"),
            result.get("litellm_response_cost"),
            headers.get("x-litellm-response-cost"),
            headers.get("x-response-cost"),
        )

        if total_cost_usd == 0.0:
            total_cost_usd = prompt_cost_usd + completion_cost_usd

        return {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "prompt_cost_usd": prompt_cost_usd,
            "completion_cost_usd": completion_cost_usd,
            "total_cost_usd": total_cost_usd,
        }
    
    def generate_embeddings(self, texts: List[str], input_type: Optional[str] = None) -> List[List[float]]:
        """
        Generate embeddings for a list of texts using LiteLLM Proxy

        Args:
            texts: List of text strings to embed
            input_type: Optional embedding input type for asymmetric models
                (e.g. "search_document" for ingestion, "search_query" for retrieval).
                Included in the request if the provider supports it; automatically
                retried without if the provider rejects it.

        Returns:
            List of embedding vectors
        """
        if not texts:
            logger.warning("Empty text list provided for embedding generation")
            return []

        self._ensure_embedding_runtime_config()

        normalized_texts = [
            (text.strip()[:self.embedding_max_text_chars] if isinstance(text, str) and text.strip() else "empty")
            for text in texts
        ]
        try:
            # Prepare request headers (OpenAI-compatible LiteLLM API)
            headers = {
                "Content-Type": "application/json",
                "accept": "application/json"
            }
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
                headers["x-litellm-api-key"] = self.api_key

            # Add team_id header for tenant isolation
            if self.team_id:
                headers["team-id"] = self.team_id

            # Prefer OpenAI-compatible endpoint and fallback to legacy engines endpoint when unsupported
            url = f"{self.proxy_url}/v1/embeddings"
            legacy_url = f"{self.proxy_url}/engines/{self.model}/embeddings"
            batch_size = self.embedding_batch_size
            all_embeddings: List[List[float]] = []
            total_batches = (len(normalized_texts) + batch_size - 1) // batch_size
            total_prompt_tokens = 0
            total_completion_tokens = 0
            total_tokens = 0
            total_prompt_cost_usd = 0.0
            total_completion_cost_usd = 0.0
            total_cost_usd = 0.0

            logger.info(
                f"Generating embeddings for {len(texts)} texts using batch_size={batch_size}, total_batches={total_batches}"
            )

            for start_index in range(0, len(normalized_texts), batch_size):
                batch_texts = normalized_texts[start_index:start_index + batch_size]
                batch_number = start_index // batch_size + 1
                logger.info(
                    f"Embedding batch {batch_number}/{total_batches}: sending {len(batch_texts)} texts "
                    f"(max_chars={max((len(text) for text in batch_texts), default=0)})"
                )

                pending_text_groups: List[List[str]] = [batch_texts]
                batch_embeddings: List[List[float]] = []
                max_timeout_attempts_for_batch = (
                    (self.embedding_request_timeout_retries + 1) * len(batch_texts)
                )
                timeout_attempts_used_for_batch = 0

                while pending_text_groups:
                    current_group = pending_text_groups.pop(0)
                    payload = {
                        "model": self.model,
                        "input": current_group
                    }
                    if not self._embedding_dimensions_unsupported:
                        payload["dimensions"] = self.embedding_dimensions
                    if input_type and not self._input_type_unsupported:
                        payload["input_type"] = input_type

                    result = {}
                    response_headers: dict[str, str] = {}
                    last_exception = None
                    last_response_text = ""
                    requeue_requested = False

                    for timeout_attempt in range(1, self.embedding_request_timeout_retries + 2):
                        try:
                            response = requests.post(
                                url,
                                json=payload,
                                headers=headers,
                                timeout=(
                                    self.embedding_request_connect_timeout,
                                    self.embedding_request_read_timeout
                                )
                            )
                            response.raise_for_status()
                            result = response.json()
                            response_headers = dict(response.headers or {})
                            if timeout_attempt > 1:
                                logger.info(
                                    f"Embedding batch {batch_number}/{total_batches}: succeeded after timeout retry "
                                    f"attempt {timeout_attempt} for subgroup size={len(current_group)}"
                                )
                            break
                        except requests.exceptions.ReadTimeout as timeout_error:
                            last_exception = timeout_error
                            last_response_text = ""
                            timeout_attempts_used_for_batch += 1
                            has_more_timeout_retries = (
                                timeout_attempt < (self.embedding_request_timeout_retries + 1)
                                and timeout_attempts_used_for_batch < max_timeout_attempts_for_batch
                            )
                            if has_more_timeout_retries:
                                logger.warning(
                                    f"Embedding batch {batch_number}/{total_batches}: read timeout "
                                    f"for subgroup size={len(current_group)} (attempt {timeout_attempt}), retrying"
                                )
                                continue

                            if timeout_attempts_used_for_batch >= max_timeout_attempts_for_batch:
                                logger.error(
                                    f"Embedding batch {batch_number}/{total_batches}: timeout retry budget exhausted "
                                    f"({timeout_attempts_used_for_batch}/{max_timeout_attempts_for_batch})"
                                )
                            break
                        except requests.exceptions.RequestException as request_error:
                            status_code = getattr(getattr(request_error, "response", None), "status_code", None)

                            # If the provider rejected input_type, mark it as
                            # unsupported and re-queue this group. The while loop
                            # rebuilds the payload without input_type and retries
                            # with a fresh attempt budget.
                            # Temporary until LiteLLM can drop unsupported
                            # provider-specific params automatically.
                            if (
                                status_code == 400
                                and "dimensions" in payload
                            ):
                                response_text = getattr(getattr(request_error, "response", None), "text", "") or ""
                                if self._explicit_embedding_dimensions:
                                    raise ValueError(
                                        "Provider rejected required embedding dimensions override "
                                        f"(model={self.model}, dimensions={self.embedding_dimensions}). "
                                        f"response={response_text}"
                                    ) from request_error
                                logger.warning(
                                    f"Embedding batch {batch_number}/{total_batches}: provider returned 400 "
                                    f"with dimensions={payload['dimensions']!r}, retrying without dimensions. "
                                    f"response={response_text}"
                                )
                                self._embedding_dimensions_unsupported = True
                                pending_text_groups.insert(0, current_group)
                                requeue_requested = True
                                break

                            if (
                                status_code == 400
                                and "input_type" in payload
                            ):
                                response_text = getattr(getattr(request_error, "response", None), "text", "") or ""
                                logger.warning(
                                    f"Embedding batch {batch_number}/{total_batches}: provider returned 400 "
                                    f"with input_type={payload['input_type']!r}, retrying without input_type. "
                                    f"response={response_text}"
                                )
                                self._input_type_unsupported = True
                                pending_text_groups.insert(0, current_group)
                                requeue_requested = True
                                break

                            supports_legacy_fallback = status_code in {404, 405, 501}
                            if supports_legacy_fallback:
                                logger.warning(
                                    f"Embedding batch {batch_number}/{total_batches}: /v1/embeddings unsupported "
                                    f"(status={status_code}), trying legacy endpoint /engines/{{model}}/embeddings"
                                )
                                try:
                                    legacy_response = requests.post(
                                        legacy_url,
                                        json={"input": current_group},
                                        headers=headers,
                                        timeout=(
                                            self.embedding_request_connect_timeout,
                                            self.embedding_request_read_timeout,
                                        ),
                                    )
                                    legacy_response.raise_for_status()
                                    result = legacy_response.json()
                                    response_headers = dict(legacy_response.headers or {})
                                    break
                                except requests.exceptions.RequestException as legacy_request_error:
                                    if isinstance(legacy_request_error, requests.exceptions.ReadTimeout):
                                        last_exception = legacy_request_error
                                        last_response_text = ""
                                        timeout_attempts_used_for_batch += 1
                                        has_more_timeout_retries = (
                                            timeout_attempt < (self.embedding_request_timeout_retries + 1)
                                            and timeout_attempts_used_for_batch < max_timeout_attempts_for_batch
                                        )
                                        if has_more_timeout_retries:
                                            logger.warning(
                                                f"Embedding batch {batch_number}/{total_batches}: read timeout from legacy endpoint "
                                                f"for subgroup size={len(current_group)} (attempt {timeout_attempt}), retrying"
                                            )
                                            continue

                                        if timeout_attempts_used_for_batch >= max_timeout_attempts_for_batch:
                                            logger.error(
                                                f"Embedding batch {batch_number}/{total_batches}: timeout retry budget exhausted "
                                                f"({timeout_attempts_used_for_batch}/{max_timeout_attempts_for_batch})"
                                            )
                                        break

                                    last_exception = legacy_request_error
                                    last_response_text = (
                                        getattr(
                                            getattr(legacy_request_error, "response", None),
                                            "text",
                                            "",
                                        )
                                        or ""
                                    )
                                    break

                            last_exception = request_error
                            last_response_text = getattr(getattr(request_error, "response", None), "text", "") or ""
                            break

                    if requeue_requested:
                        continue

                    if result:
                        usage_metrics = self._extract_usage_metrics(result, response_headers)
                        total_prompt_tokens += int(usage_metrics["prompt_tokens"])
                        total_completion_tokens += int(usage_metrics["completion_tokens"])
                        total_tokens += int(usage_metrics["total_tokens"])
                        total_prompt_cost_usd += float(usage_metrics["prompt_cost_usd"])
                        total_completion_cost_usd += float(usage_metrics["completion_cost_usd"])
                        total_cost_usd += float(usage_metrics["total_cost_usd"])

                        # Extract embeddings from response in index order
                        batch_data = result.get("data", [])
                        if not isinstance(batch_data, list):
                            raise ValueError("Unexpected embeddings response format: 'data' must be a list")

                        indices: List[int] = []
                        for item in batch_data:
                            if "index" not in item:
                                raise ValueError(
                                    "Unexpected embeddings response format: missing 'index' field"
                                )

                            index_value = item["index"]
                            if not isinstance(index_value, int):
                                raise ValueError(
                                    "Unexpected embeddings response format: 'index' must be an integer"
                                )
                            if index_value < 0:
                                raise ValueError(
                                    "Unexpected embeddings response format: 'index' must be >= 0"
                                )

                            indices.append(index_value)

                        if len(set(indices)) != len(indices):
                            raise ValueError(
                                "Unexpected embeddings response format: duplicate 'index' values in 'data'"
                            )

                        if indices and max(indices) >= len(current_group):
                            raise ValueError(
                                "Unexpected embeddings response format: 'index' out of bounds"
                            )

                        sorted_batch_data = sorted(batch_data, key=lambda item: item["index"])
                        current_embeddings: List[List[float]] = []
                        for item in sorted_batch_data:
                            if "embedding" not in item:
                                raise ValueError(
                                    "Unexpected embeddings response format: missing 'embedding' field"
                                )

                            embedding = item["embedding"]
                            if embedding is None:
                                raise ValueError(
                                    "Unexpected embeddings response format: 'embedding' cannot be None"
                                )

                            current_embeddings.append(embedding)

                        if len(current_embeddings) != len(current_group):
                            raise ValueError(
                                f"Embedding response size mismatch: expected {len(current_group)} embeddings, "
                                f"got {len(current_embeddings)}"
                            )

                        batch_embeddings.extend(current_embeddings)
                        continue

                    if (
                        last_exception
                        and (
                            "Invalid parameter combination" in last_response_text
                            or (
                                isinstance(last_exception, requests.exceptions.ReadTimeout)
                                and timeout_attempts_used_for_batch < max_timeout_attempts_for_batch
                            )
                        )
                        and len(current_group) > 1
                    ):
                        split_index = len(current_group) // 2
                        left_group = current_group[:split_index]
                        right_group = current_group[split_index:]
                        split_reason = (
                            f"invalid parameter combination: {last_response_text}"
                            if "Invalid parameter combination" in last_response_text
                            else f"read timeout: {str(last_exception)}"
                        )
                        logger.warning(
                            f"Embedding batch {batch_number}/{total_batches}: fallback split triggered due to {split_reason}. "
                            f"Subgroup size={len(current_group)}"
                        )
                        logger.warning(
                            f"Embedding batch {batch_number}/{total_batches}: splitting subgroup size={len(current_group)} "
                            f"into sizes {len(left_group)} and {len(right_group)}"
                        )
                        pending_text_groups = [left_group, right_group] + pending_text_groups
                        continue

                    if last_exception:
                        raise last_exception

                    raise ValueError("Embedding request failed without response or exception")

                all_embeddings.extend(batch_embeddings)

            self.last_embedding_usage = {
                "model": str(self.model or ""),
                "prompt_tokens": total_prompt_tokens,
                "completion_tokens": total_completion_tokens,
                "total_tokens": total_tokens,
                "prompt_cost_usd": round(total_prompt_cost_usd, 8),
                "completion_cost_usd": round(total_completion_cost_usd, 8),
                "total_cost_usd": round(total_cost_usd, 8),
                "batch_count": total_batches,
                "input_count": len(normalized_texts),
            }

            logger.info(f"Successfully generated {len(all_embeddings)} embeddings")
            return all_embeddings
            
        except requests.exceptions.RequestException as e:
            status_code = getattr(getattr(e, "response", None), "status_code", None)
            response_text = getattr(getattr(e, "response", None), "text", None)
            logger.error(
                f"Error calling LiteLLM proxy for embeddings model={self.model}: {str(e)}; "
                f"status_code={status_code}; response={response_text}"
            )
            raise
        except Exception as e:
            logger.error(f"Error generating embeddings: {str(e)}")
            raise
    
    def generate_embedding(self, text: str, input_type: Optional[str] = None) -> List[float]:
        """
        Generate embedding for a single text

        Args:
            text: Text string to embed
            input_type: Optional embedding input type (see generate_embeddings)

        Returns:
            Embedding vector
        """
        embeddings = self.generate_embeddings([text], input_type=input_type)
        return embeddings[0] if embeddings else []


    def generate_llm_response(
        self,
        prompt: str,
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 1024
    ) -> str:
        """
        Generate text response using LLM via LiteLLM Proxy

        Args:
            prompt: The prompt/message to send to the LLM
            model: The model to use
            temperature: Temperature for generation (0.0-1.0)
            max_tokens: Maximum tokens in response

        Returns:
            LLM-generated response text
        """
        try:
            self._ensure_llm_runtime_config()

            # Prepare request headers
            headers = {
                "Content-Type": "application/json",
                "accept": "application/json"
            }
            if self.api_key:
                headers["x-litellm-api-key"] = self.api_key

            # Add team_id header for tenant isolation if available
            if self.team_id:
                headers["team-id"] = self.team_id

            payload = {
                "model": model,
                "messages": [
                    {"role": "user", "content": prompt}
                ],
                "temperature": temperature,
                "max_tokens": max_tokens
            }

            # Make request to LiteLLM completion endpoint
            url = f"{self.proxy_url}/chat/completions"
            logger.debug(f"Sending LLM request to {url} with model {model}")
            logger.debug(f"Request headers: team-id={headers.get('team-id')}, has_api_key={bool(headers.get('x-litellm-api-key'))}")

            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=self.llm_request_timeout
            )

            response.raise_for_status()

            # Parse response
            result = response.json()
            usage_metrics = self._extract_usage_metrics(result, dict(response.headers or {}))

            self.last_llm_usage = {
                "model": str(model),
                "prompt_tokens": int(usage_metrics["prompt_tokens"]),
                "completion_tokens": int(usage_metrics["completion_tokens"]),
                "total_tokens": int(usage_metrics["total_tokens"]),
                "prompt_cost_usd": round(float(usage_metrics["prompt_cost_usd"]), 8),
                "completion_cost_usd": round(float(usage_metrics["completion_cost_usd"]), 8),
                "total_cost_usd": round(float(usage_metrics["total_cost_usd"]), 8),
            }
            self.llm_usage_history.append(dict(self.last_llm_usage))

            # Extract response text
            if "choices" in result and len(result["choices"]) > 0:
                llm_response = result["choices"][0].get("message", {}).get("content", "")
                logger.info(f"Successfully generated LLM response (length: {len(llm_response)} chars)")
                return llm_response
            else:
                logger.warning(f"Unexpected LLM response format: {result}")
                return ""

        except requests.exceptions.RequestException as e:
            logger.error(f"Error calling LiteLLM proxy for completion: {str(e)}")
            raise
        except Exception as e:
            logger.error(f"Error generating LLM response: {str(e)}")
            raise
 