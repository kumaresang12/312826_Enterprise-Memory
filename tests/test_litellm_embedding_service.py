import requests
import pytest

from src.reinvention_ai_enterprise_memory.core.processors.litellm_embedding import (
    LiteLLMEmbeddingService,
)


class FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200, text: str = ""):
        self._payload = payload
        self.status_code = status_code
        self.text = text

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError("http error")

    def json(self) -> dict:
        return self._payload


def _service(**overrides) -> LiteLLMEmbeddingService:
    defaults = {
        "proxy_url": "http://litellm:4000",
        "api_key": "test-key",
        "model": "cohere.embed-multilingual-v3",
        "embedding_batch_size": 2,
        "embedding_max_text_chars": 10,
        "embedding_request_connect_timeout": 1,
        "embedding_request_read_timeout": 1,
        "embedding_request_timeout_retries": 1,
    }
    defaults.update(overrides)
    return LiteLLMEmbeddingService(**defaults)


def test_generate_embeddings_batches_and_preserves_index_order(monkeypatch):
    service = _service(embedding_batch_size=2, embedding_max_text_chars=5)
    calls = []

    def fake_post(url, json, headers, timeout):
        assert isinstance(timeout, tuple)
        assert len(timeout) == 2
        assert timeout[0] == service.embedding_request_connect_timeout
        assert timeout[1] == service.embedding_request_read_timeout
        calls.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        if len(calls) == 1:
            assert json["input"] == ["hello", "empty"]
            return FakeResponse(
                {
                    "data": [
                        {"index": 1, "embedding": [2.0]},
                        {"index": 0, "embedding": [1.0]},
                    ]
                }
            )

        assert json["input"] == ["abc"]
        return FakeResponse({"data": [{"index": 0, "embedding": [3.0]}]})

    monkeypatch.setattr(requests, "post", fake_post)

    result = service.generate_embeddings(["  hello world  ", "", "abcdef"])

    assert len(calls) == 2
    assert result == [[1.0], [2.0], [3.0]]


def test_generate_embeddings_retries_once_on_read_timeout(monkeypatch):
    service = _service(embedding_request_timeout_retries=1)
    call_count = {"count": 0}

    def fake_post(url, json, headers, timeout):
        assert isinstance(timeout, tuple)
        assert len(timeout) == 2
        assert timeout[0] == service.embedding_request_connect_timeout
        assert timeout[1] == service.embedding_request_read_timeout
        call_count["count"] += 1
        if call_count["count"] == 1:
            raise requests.exceptions.ReadTimeout("simulated timeout")
        return FakeResponse({"data": [{"index": 0, "embedding": [9.0]}]})

    monkeypatch.setattr(requests, "post", fake_post)

    result = service.generate_embeddings(["retry-me"])

    assert call_count["count"] == 2
    assert result == [[9.0]]


def test_generate_embeddings_splits_group_on_invalid_parameter_combination(monkeypatch):
    service = _service(embedding_batch_size=4)
    call_inputs = []

    def fake_post(url, json, headers, timeout):
        assert isinstance(timeout, tuple)
        assert len(timeout) == 2
        assert timeout[0] == service.embedding_request_connect_timeout
        assert timeout[1] == service.embedding_request_read_timeout
        current_inputs = json["input"]
        call_inputs.append(current_inputs)

        if len(current_inputs) > 2:
            response = requests.Response()
            response.status_code = 400
            response._content = b"Invalid parameter combination"
            error = requests.exceptions.RequestException(
                "invalid combination", response=response
            )
            raise error

        return FakeResponse(
            {
                "data": [
                    {"index": idx, "embedding": [float(len(text))]}
                    for idx, text in enumerate(current_inputs)
                ]
            }
        )

    monkeypatch.setattr(requests, "post", fake_post)

    result = service.generate_embeddings(["a", "bb", "ccc", "dddd"])

    assert call_inputs == [["a", "bb", "ccc", "dddd"], ["a", "bb"], ["ccc", "dddd"]]
    assert result == [[1.0], [2.0], [3.0], [4.0]]


def test_generate_embeddings_raises_for_partial_response(monkeypatch):
    service = _service(embedding_batch_size=2)

    def fake_post(url, json, headers, timeout):
        assert isinstance(timeout, tuple)
        assert len(timeout) == 2
        assert timeout[0] == service.embedding_request_connect_timeout
        assert timeout[1] == service.embedding_request_read_timeout
        return FakeResponse({"data": [{"index": 0, "embedding": [1.0]}]})

    monkeypatch.setattr(requests, "post", fake_post)

    with pytest.raises(ValueError, match="Embedding response size mismatch"):
        service.generate_embeddings(["one", "two"])


def test_generate_embeddings_truncates_text_over_max_chars(monkeypatch):
    service = _service(embedding_batch_size=5, embedding_max_text_chars=3)

    def fake_post(url, json, headers, timeout):
        assert json["input"] == ["abc"]
        return FakeResponse({"data": [{"index": 0, "embedding": [1.0]}]})

    monkeypatch.setattr(requests, "post", fake_post)

    result = service.generate_embeddings(["abcdef"])

    assert result == [[1.0]]


def test_generate_embeddings_normalizes_whitespace_only_texts_to_empty(monkeypatch):
    service = _service(embedding_batch_size=10)

    def fake_post(url, json, headers, timeout):
        assert json["input"] == ["empty", "empty", "empty"]
        return FakeResponse(
            {
                "data": [
                    {"index": 0, "embedding": [1.0]},
                    {"index": 1, "embedding": [2.0]},
                    {"index": 2, "embedding": [3.0]},
                ]
            }
        )

    monkeypatch.setattr(requests, "post", fake_post)

    result = service.generate_embeddings(["   ", "\t", ""])

    assert result == [[1.0], [2.0], [3.0]]


@pytest.mark.parametrize("status_code", [404, 405, 501])
def test_generate_embeddings_falls_back_to_legacy_endpoint(monkeypatch, status_code):
    service = _service(embedding_batch_size=5)
    called_urls = []

    def fake_post(url, json, headers, timeout):
        called_urls.append(url)

        if url.endswith("/v1/embeddings"):
            response = requests.Response()
            response.status_code = status_code
            error = requests.exceptions.RequestException("unsupported endpoint", response=response)
            raise error

        assert url.endswith(f"/engines/{service.model}/embeddings")
        assert json == {"input": ["hello"]}
        return FakeResponse({"data": [{"index": 0, "embedding": [7.0]}]})

    monkeypatch.setattr(requests, "post", fake_post)

    result = service.generate_embeddings(["hello"])

    assert called_urls[0].endswith("/v1/embeddings")
    assert called_urls[1].endswith(f"/engines/{service.model}/embeddings")
    assert result == [[7.0]]


def test_generate_embeddings_raises_connect_timeout(monkeypatch):
    service = _service(embedding_request_timeout_retries=2)
    call_count = {"count": 0}

    def fake_post(url, json, headers, timeout):
        call_count["count"] += 1
        raise requests.exceptions.ConnectTimeout("connect timeout")

    monkeypatch.setattr(requests, "post", fake_post)

    with pytest.raises(requests.exceptions.ConnectTimeout):
        service.generate_embeddings(["hello"])

    assert call_count["count"] == 1
