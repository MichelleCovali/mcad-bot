"""Reproduce account failures without provider credentials or a network."""
from datetime import timedelta
import json
from unittest.mock import Mock, patch

import pytest
import requests
from sqlalchemy import select

from mcad.ai_monitor import (AIResponseError, AIResponseRetryableError, OpenAIResponsesClient,
                             get_monitor_status, run_monitor_once, update_monitor_settings)
from mcad.models import CandidateDelivery, WorkerLease
from test_ai_monitor import FakeClient, response
from test_incremental_monitor import (NOW, found_at, monitor, run_at, search,
                                      seed_checkpoint, verified_at)
from test_response_background import FixtureResponse
from test_verification_batches import BackgroundProvider, monitor_setup


PRIVATE = "private-key-and-provider-details"
BLOCK = {"code": "credit_balance_exhausted", "type": "insufficient_quota", "message": PRIVATE}


@pytest.mark.parametrize("status,body,code", [
    (429, {"error": BLOCK}, "credit_balance_exhausted"),
    (429, {"error": {"type": "insufficient_quota"}}, "insufficient_quota"),
    (429, {"error": {"code": "project_spend_limit_exceeded"}}, "project_spend_limit_exceeded"),
    (429, {"error": {"code": "rate_limit_exceeded"}}, "rate_limit_exceeded"),
    (429, {"error": {"code": [PRIVATE]}}, "rate_limit_exceeded"),
    (401, {"error": PRIVATE}, "invalid_api_key"),
    (403, {}, "permission_denied"),
    (404, {"error": {"code": "model_not_found"}}, "model_not_found"),
    (400, {"error": {"message": PRIVATE * 500}}, "request_rejected"),
    (503, {}, "service_unavailable"),
])
def test_safe_provider_messages(monkeypatch, status, body, code):
    post = Mock(return_value=FixtureResponse(status, body))
    monkeypatch.setattr(requests, "post", post)
    with pytest.raises(AIResponseError) as caught:
        OpenAIResponsesClient(PRIVATE).create_response({})
    assert caught.value.provider_code == code
    assert PRIVATE not in str(caught.value)
    post.assert_called_once()


def test_blocked_search_stops_before_gap_then_resumes_same_interval(monitor, monkeypatch):
    factory, settings = monitor
    reported = NOW - timedelta(hours=5)
    lead = found_at(reported)["candidates"][0]
    seed_checkpoint(factory, NOW - timedelta(hours=4), deferred=[lead])
    post = Mock(return_value=FixtureResponse(429, {"error": BLOCK}))
    monkeypatch.setattr(requests, "post", post)
    blocked = run_at(monitor, NOW, OpenAIResponsesClient(PRIVATE))
    post.assert_called_once()
    assert PRIVATE not in json.dumps(blocked)
    assert blocked["status"] == "failed" and "credits" in blocked["error"]
    audit = blocked["coverage"]
    assert audit["providerError"] == "credit_balance_exhausted"
    assert audit["providerMessage"] == blocked["error"]
    assert [p["status"] for p in audit["passes"]] == ["failed", "skipped_provider"]
    assert audit["verification"]["status"] == "skipped_provider"
    assert audit["deferredLeads"] == [lead]
    assert not audit["discoveryCheckpointEligible"] and blocked["estimatedUsd"] is None
    assert blocked["candidatesCreated"] == 0
    with factory() as session:
        assert session.scalar(select(CandidateDelivery)) is None
        assert session.scalar(select(WorkerLease)) is None
    with patch("mcad.ai_monitor.utcnow", return_value=NOW + timedelta(hours=4)):
        status = get_monitor_status(factory, settings)
        assert status["effectiveEnabled"] and status["usageToday"]["runs"] == 2
        recovered = run_monitor_once(factory, settings, trigger="scheduled", client=FakeClient(
            search(), search(gap=True), response(verified_at(reported), opened=True)))
    assert recovered["coverage"]["windowStart"] == audit["windowStart"]
    assert recovered["status"] == "completed" and recovered["candidatesCreated"] == 1
    assert not recovered["coverage"]["deferredLeads"]
    assert "providerError" not in recovered["coverage"]


def test_second_pass_block_preserves_first_pass_and_cost(monitor, monkeypatch):
    factory, settings = monitor
    update_monitor_settings(factory, settings, {"costRates": {
        "discoveryInput": 1, "discoveryOutput": 2, "verificationInput": 3,
        "verificationOutput": 4, "webCalls": 10}})
    first = found_at(NOW - timedelta(hours=1))
    post = Mock(side_effect=[FixtureResponse(body=search(first)), FixtureResponse(429, {"error": BLOCK})])
    monkeypatch.setattr(requests, "post", post)
    result = run_at(monitor, NOW, OpenAIResponsesClient(PRIVATE))
    assert post.call_count == 2 and result["status"] == "failed"
    assert result["coverage"]["deferredLeads"] == first["candidates"]
    assert result["knownEstimatedUsd"] > 0 and result["estimatedUsd"] is None
    assert result["coverage"]["discoveryCheckpointEligible"] is False


def test_block_on_first_verification_does_not_submit_second_batch(monitor_setup):
    factory, settings = monitor_setup
    provider = BackgroundProvider()
    provider.create_background_response = Mock(return_value={"status": "failed", "error": BLOCK})
    result = run_monitor_once(factory, settings, client=provider)
    provider.create_background_response.assert_called_once()
    assert result["status"] == "failed" and PRIVATE not in json.dumps(result)
    assert result["coverage"]["providerError"] == "credit_balance_exhausted"
    assert len(result["coverage"]["deferredLeads"]) == 3
    assert [b["status"] for b in result["coverage"]["verification"]["batches"]] == [
        "failed", "skipped_provider"]


def test_polling_distinguishes_rate_limit_from_credit_block(monkeypatch):
    get = Mock(side_effect=[FixtureResponse(429, {}), FixtureResponse(429, {"error": BLOCK})])
    monkeypatch.setattr(requests, "get", get)
    client = OpenAIResponsesClient(PRIVATE)
    with pytest.raises(AIResponseRetryableError):
        client.retrieve_response("resp_test")
    with pytest.raises(AIResponseError) as caught:
        client.retrieve_response("resp_test")
    assert caught.value.blocks_run and not isinstance(caught.value, AIResponseRetryableError)
