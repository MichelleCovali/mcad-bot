"""Provider background HTTP checks use synthetic Responses API responses."""
import json
from unittest.mock import Mock

import pytest
import requests

from mcad.ai_monitor import AIResponseError, AIResponseNotFound, AIResponseRetryableError, OpenAIResponsesClient


BASE_URL = "https://api.openai.com/v1/responses"
RESPONSE_ID = "resp_mcad_fixture"


class FixtureResponse:
    def __init__(self, status_code=200, body=None):
        self.status_code = status_code
        self.body = json.dumps(body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def iter_content(self, *_args):
        yield self.body


def test_background_submission_preserves_temporary_storage_and_request_budgets(monkeypatch):
    queued = {"id": RESPONSE_ID, "status": "queued"}
    post = Mock(return_value=FixtureResponse(body=queued))
    monkeypatch.setattr(requests, "post", post)
    payload = {"store": False, "model": "gpt-6.1-sol", "max_tool_calls": 8, "max_output_tokens": 4000,
               "include": ["web_search_call.action.sources"]}

    assert OpenAIResponsesClient("fixture").create_background_response(payload) == queued
    post.assert_called_once_with(
        BASE_URL, json={**payload, "background": True, "stream": False},
        headers={"Authorization": "Bearer fixture", "Content-Type": "application/json"},
        timeout=(10, 30), stream=True, allow_redirects=False,
    )
    assert payload["store"] is False
    assert "background" not in payload and "stream" not in payload


def test_background_retrieval_includes_verification_trace_and_returns_usage(monkeypatch):
    completed = {"id": RESPONSE_ID, "status": "completed", "usage": {"input_tokens": 40},
                 "output": [{"type": "web_search_call", "action": {"sources": []}}]}
    get = Mock(return_value=FixtureResponse(body=completed))
    monkeypatch.setattr(requests, "get", get)

    assert OpenAIResponsesClient("fixture").retrieve_response(RESPONSE_ID) == completed
    get.assert_called_once_with(
        f"{BASE_URL}/{RESPONSE_ID}", params={"include[]": "web_search_call.action.sources"},
        headers={"Authorization": "Bearer fixture", "Content-Type": "application/json"},
        timeout=(10, 15), stream=True, allow_redirects=False,
    )


def test_background_cancellation_uses_only_the_response_id(monkeypatch):
    cancelled = {"id": RESPONSE_ID, "status": "cancelled", "usage": {"input_tokens": 20}}
    post = Mock(return_value=FixtureResponse(body=cancelled))
    monkeypatch.setattr(requests, "post", post)

    assert OpenAIResponsesClient("fixture").cancel_response(RESPONSE_ID) == cancelled
    post.assert_called_once_with(
        f"{BASE_URL}/{RESPONSE_ID}/cancel",
        headers={"Authorization": "Bearer fixture", "Content-Type": "application/json"},
        timeout=(10, 15), stream=True, allow_redirects=False,
    )


@pytest.mark.parametrize(("status_code", "error_type"), [
    (302, AIResponseError), (403, AIResponseError), (404, AIResponseNotFound),
    (408, AIResponseRetryableError), (429, AIResponseRetryableError), (502, AIResponseRetryableError),
])
def test_failed_retrieval_distinguishes_expired_fatal_and_retryable_errors(monkeypatch, status_code, error_type):
    get = Mock(return_value=FixtureResponse(status_code, {"error": "details that must remain private"}))
    monkeypatch.setattr(requests, "get", get)

    with pytest.raises(error_type) as raised:
        OpenAIResponsesClient("fixture").retrieve_response(RESPONSE_ID)
    assert type(raised.value) is error_type
    assert "details" not in str(raised.value)
    get.assert_called_once()


def test_only_status_transport_timeout_can_retry_the_same_response(monkeypatch):
    post = Mock(side_effect=requests.Timeout("provider detail"))
    get = Mock(side_effect=requests.Timeout("provider detail"))
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(requests, "get", get)
    client = OpenAIResponsesClient("fixture")

    with pytest.raises(AIResponseError, match="The OpenAI request timed out.") as submission:
        client.create_background_response({})
    assert type(submission.value) is AIResponseError
    with pytest.raises(AIResponseRetryableError, match="The OpenAI request timed out."):
        client.retrieve_response(RESPONSE_ID)
    post.assert_called_once()
    get.assert_called_once()


@pytest.mark.parametrize("body", [
    [], {"id": RESPONSE_ID, "status": "future_state"},
    {"id": "resp_other", "status": "completed"}, {"id": RESPONSE_ID, "status": []},
])
def test_invalid_background_responses_fail_as_provider_errors(monkeypatch, body):
    monkeypatch.setattr(requests, "get", Mock(return_value=FixtureResponse(body=body)))

    with pytest.raises(AIResponseError) as raised:
        OpenAIResponsesClient("fixture").retrieve_response(RESPONSE_ID)
    assert type(raised.value) is AIResponseError


@pytest.mark.parametrize("response_id", [None, "https://example.test/resp_1", "resp_a/../resp_b", "resp_1?x=y"])
def test_invalid_background_ids_are_never_sent_to_the_provider(monkeypatch, response_id):
    get = Mock()
    monkeypatch.setattr(requests, "get", get)

    with pytest.raises(AIResponseError, match="response ID is invalid"):
        OpenAIResponsesClient("fixture").retrieve_response(response_id)
    get.assert_not_called()
